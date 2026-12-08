"""A conversation's record: `agent_event` rows in order, published on Redis as they land.

Postgres is the record and Redis is the fan-out, as in Wiener (`wiener_api/services/stream.py`):
a page catches up from Postgres after its last `seq`, then follows Redis. Streamed text goes to
Redis only; a lost piece is survivable because the whole text lands as an event. **Redis being
down never stops a turn**: publishing is best effort, the record is not.

A stop is a Redis key the loop reads between steps and between streamed pieces; it expires on
its own, so a stop nobody read cannot outlive a turn by long.
"""

import json
import logging
from datetime import UTC, datetime

from comeni_ai.agent.events import Event
from pydantic import TypeAdapter
from sqlalchemy import delete, func, select

from mendel_api.db import session_scope
from mendel_api.models import AgentEvent, PipelineAuthoringSession
from mendel_api.settings import settings

log = logging.getLogger(__name__)

EVENT: TypeAdapter = TypeAdapter(Event)
STOP_SECONDS = 600


def redis():
    """The seam tests replace with `fakeredis`."""
    from redis import Redis

    return Redis.from_url(settings.redis_url, decode_responses=True)


def channel(session_id: str) -> str:
    return f"agent:{session_id}"


def _stop_key(session_id: str) -> str:
    return f"agent:stop:{session_id}"


def _flat(row: AgentEvent) -> dict:
    return {"seq": row.seq, "kind": row.kind, "turn": row.turn_seq, **(row.body or {}),
            "at": row.at.isoformat()}


class EventStore:
    """Appends events with the session's next `seq`, under the session row's lock."""

    def append(self, session_id: str, event: Event, at: datetime | None = None) -> int:
        body = event.model_dump(mode="json", exclude={"kind", "turn"})
        with session_scope() as db:
            session = db.get(PipelineAuthoringSession, session_id, with_for_update=True)
            # The page's poll notices a new event by the session's version, as it did a block.
            session.row_version += 1
            last = db.scalar(select(func.max(AgentEvent.seq))
                             .where(AgentEvent.session_id == session_id))
            seq = 0 if last is None else last + 1
            db.add(AgentEvent(session_id=session_id, seq=seq, turn_seq=event.turn,
                              kind=event.kind.value, body=body, at=at or datetime.now(UTC)))
        return seq


def events(session_id: str, after: int = -1) -> list[dict]:
    """The session's events after `after`, flat: `seq`, `kind`, `turn` and the body's fields."""
    with session_scope() as db:
        rows = db.scalars(select(AgentEvent)
                          .where(AgentEvent.session_id == session_id, AgentEvent.seq > after)
                          .order_by(AgentEvent.seq)).all()
        return [_flat(r) for r in rows]


def typed(session_id: str, before_turn: int | None = None) -> list[Event]:
    """The session's events as the core's types, those of turns before `before_turn`."""
    out = []
    for flat in events(session_id):
        if before_turn is not None and flat["turn"] >= before_turn:
            continue
        out.append(EVENT.validate_python({k: v for k, v in flat.items()
                                          if k not in ("seq", "at")}))
    return out


def delete_turn(session_id: str, turn: int) -> None:
    """Forget what a failed turn recorded, before it is tried again."""
    with session_scope() as db:
        db.execute(delete(AgentEvent).where(AgentEvent.session_id == session_id,
                                            AgentEvent.turn_seq == turn))


def _publish(session_id: str, message: dict) -> None:
    try:
        redis().publish(channel(session_id), json.dumps(message))
    except Exception:  # noqa: BLE001 — the record stands; a page catches up from Postgres
        log.warning("could not publish on %s", channel(session_id), exc_info=True)


class PostgresRedisSink:
    """Records each event, as `kept` says the record keeps it, then publishes it."""

    def __init__(self, session_id: str, store: EventStore | None = None,
                 kept=lambda event: event) -> None:
        self.session_id = session_id
        self.store = store or EventStore()
        self.kept = kept

    def emit(self, event: Event) -> None:
        event, at = self.kept(event), datetime.now(UTC)
        seq = self.store.append(self.session_id, event, at)
        _publish(self.session_id, {"seq": seq, **event.model_dump(mode="json"),
                                   "at": at.isoformat()})

    def delta(self, turn: int, text: str) -> None:
        _publish(self.session_id, {"delta": text, "turn": turn})


class RedisControls:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id

    def stopped(self) -> bool:
        try:
            return bool(redis().exists(_stop_key(self.session_id)))
        except Exception:  # noqa: BLE001 — with Redis down nobody could have asked to stop
            return False


def request_stop(session_id: str) -> None:
    redis().set(_stop_key(session_id), "1", ex=STOP_SECONDS)


def clear_stop(session_id: str) -> None:
    try:
        redis().delete(_stop_key(session_id))
    except Exception:  # noqa: BLE001
        log.warning("could not clear the stop for %s", session_id, exc_info=True)


def blocks_of(turn_events: list[dict]) -> list[dict]:
    """One turn's events as the old screen's blocks. **Temporary**: the chat in
    `frontend/src/chat/` reads events, and this goes with the old thread (slice 1, task 4)."""
    out: list[dict] = []
    results = {e["call_id"]: e for e in turn_events if e["kind"] == "tool_result"}
    for index, e in enumerate(turn_events):
        turn = e["turn"]
        if e["kind"] == "text":
            later = turn_events[index + 1:]
            narration = any(x["kind"] == "tool_call" for x in later)
            out.append({"id": f"say-{turn}-{e['seq']}", "kind": "message", "text": e["text"],
                        "narration": narration})
        elif e["kind"] == "tool_call":
            note = e.get("note") or {}
            done = results.get(e["call_id"])
            line = {"id": f"tool-{turn}-{e['seq']}", "kind": "tool", "name": e["name"]}
            if done is None:
                line |= {"ok": True, "running": True, "label": note.get("doing")
                         or note.get("label") or e["name"]}
            else:
                line |= {"ok": done["ok"], "label": note.get("label") or e["name"]}
                if done.get("refusal"):
                    line["summary"] = done["refusal"]
                if (done.get("note") or {}).get("node"):
                    line["node"] = done["note"]["node"]
            out.append(line)
        elif e["kind"] == "card" and e["card"] == "question":
            body = e["body"]
            out.append({"id": f"ask-{turn}", "kind": "ask", "question_id": body.get("id", ""),
                        "question": body.get("question", ""), "shape": body.get("shape", ""),
                        "options": body.get("options", []), "unit": body.get("unit", ""),
                        "type_id": body.get("type_id")})
        elif e["kind"] == "card" and e["card"] == "command":
            body = e["body"]
            out.append({"id": f"command-{turn}-{e['seq']}", "kind": "command",
                        "command": body.get("command", ""),
                        "read_only": body.get("read_only", False),
                        "because": body.get("because", "")})
        elif e["kind"] == "turn_end" and e["reason"] in ("failed", "limit", "stopped"):
            notice = {"failed": "refusal", "limit": "limit", "stopped": "limit"}[e["reason"]]
            block = {"id": f"{'failed' if notice == 'refusal' else 'limit'}-{turn}",
                     "kind": "notice", "notice": notice, "text": e.get("text") or _ENDED_TEXT[
                         e["reason"]]}
            if e.get("code"):
                block["code"] = e["code"]
            out.append(block)
    return out


_ENDED_TEXT = {
    "failed": "Something went wrong. Try again.",
    "limit": "I stopped here: this took more steps than one turn allows. Tell me to go on, or "
             "ask me something.",
    "stopped": "Stopped.",
}
