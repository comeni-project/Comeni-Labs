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
from sqlalchemy import delete, select

from mendel_api.db import session_scope
from mendel_api.models import AgentConversation, AgentEvent
from mendel_api.settings import settings

log = logging.getLogger(__name__)

EVENT: TypeAdapter = TypeAdapter(Event)
STOP_SECONDS = 600


def redis():
    """The seam tests replace with `fakeredis`."""
    from redis import Redis

    return Redis.from_url(settings.redis_url, decode_responses=True)


def channel(conversation_id: str) -> str:
    return f"agent:{conversation_id}"


def _stop_key(conversation_id: str) -> str:
    return f"agent:stop:{conversation_id}"


def _flat(row: AgentEvent) -> dict:
    return {"seq": row.seq, "kind": row.kind, "turn": row.turn_seq, **(row.body or {}),
            "at": row.at.isoformat()}


class EventStore:
    """Appends events with the conversation's next `seq`, under the conversation row's lock."""

    def append(self, conversation_id: str, event: Event, at: datetime | None = None) -> int | None:
        """The event's `seq`; `None` when the conversation is gone (its draft was deleted while
        a turn was still writing): the event is dropped with it."""
        body = event.model_dump(mode="json", exclude={"kind", "turn"})
        with session_scope() as db:
            conversation = db.get(AgentConversation, conversation_id, with_for_update=True)
            if conversation is None:
                return None
            # A page polling the conversation notices a new event by its version.
            conversation.row_version += 1
            seq = conversation.event_seq + 1
            conversation.event_seq = seq
            db.add(AgentEvent(conversation_id=conversation_id, seq=seq, turn_seq=event.turn,
                              kind=event.kind.value, body=body, at=at or datetime.now(UTC)))
        return seq


def events(conversation_id: str, after: int = -1) -> list[dict]:
    """The conversation's events after `after`, flat: `seq`, `kind`, `turn` and the body's
    fields."""
    with session_scope() as db:
        rows = db.scalars(select(AgentEvent)
                          .where(AgentEvent.conversation_id == conversation_id,
                                 AgentEvent.seq > after)
                          .order_by(AgentEvent.seq)).all()
        return [_flat(r) for r in rows]


def typed(conversation_id: str, before_turn: int | None = None) -> list[Event]:
    """The conversation's events as the core's types, those of turns before `before_turn`."""
    out = []
    for flat in events(conversation_id):
        if before_turn is not None and flat["turn"] >= before_turn:
            continue
        out.append(EVENT.validate_python({k: v for k, v in flat.items()
                                          if k not in ("seq", "at")}))
    return out


def delete_turn(conversation_id: str, turn: int) -> None:
    """Forget what a failed turn recorded, before it is tried again."""
    with session_scope() as db:
        db.execute(delete(AgentEvent).where(AgentEvent.conversation_id == conversation_id,
                                            AgentEvent.turn_seq == turn))


def _publish(conversation_id: str, message: dict) -> None:
    try:
        redis().publish(channel(conversation_id), json.dumps(message))
    except Exception:  # noqa: BLE001 — the record stands; a page catches up from Postgres
        log.warning("could not publish on %s", channel(conversation_id), exc_info=True)


class PostgresRedisSink:
    """Records each event, as `kept` says the record keeps it, then publishes it."""

    def __init__(self, conversation_id: str, store: EventStore | None = None,
                 kept=lambda event: event) -> None:
        self.conversation_id = conversation_id
        self.store = store or EventStore()
        self.kept = kept

    def emit(self, event: Event) -> None:
        event, at = self.kept(event), datetime.now(UTC)
        seq = self.store.append(self.conversation_id, event, at)
        if seq is None:
            return
        _publish(self.conversation_id, {"seq": seq, **event.model_dump(mode="json"),
                                   "at": at.isoformat()})

    def delta(self, turn: int, text: str) -> None:
        _publish(self.conversation_id, {"delta": text, "turn": turn})


class RedisControls:
    def __init__(self, conversation_id: str) -> None:
        self.conversation_id = conversation_id

    def stopped(self) -> bool:
        try:
            return bool(redis().exists(_stop_key(self.conversation_id)))
        except Exception:  # noqa: BLE001 — with Redis down nobody could have asked to stop
            return False


def request_stop(conversation_id: str) -> None:
    redis().set(_stop_key(conversation_id), "1", ex=STOP_SECONDS)


def clear_stop(conversation_id: str) -> None:
    try:
        redis().delete(_stop_key(conversation_id))
    except Exception:  # noqa: BLE001
        log.warning("could not clear the stop for %s", conversation_id, exc_info=True)
