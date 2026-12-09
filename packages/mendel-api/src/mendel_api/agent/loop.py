"""The builder agent's turns (#463, step 2 of the agent rework): one job per person's message.

The turn itself is `comeni_ai.agent.loop.ComeniLoop`, run with the builder's description
(`builder.py`). What is Mendel's is around it: one turn per session at a time, the record
(`record.py`: events in Postgres, published on Redis), one `ai_invocation` row per model call,
and the turn row's state. A failure fails the turn with its code; a turn never stays pending.
"""

import asyncio
import difflib
import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from secrets import token_hex

import sqlalchemy as sa
from comeni_ai.agent import AgentTransport
from comeni_ai.agent.events import Card, Compacted, Ended, Said, ToolReturned, TurnEnd, Used
from comeni_ai.agent.history import messages as history
from comeni_ai.agent.loop import DECLINED, ComeniLoop, code_of, said_of
from comeni_ai.client import LiteLLMTransport, context_window
from comeni_core.diagnostics import coded
from comeni_core.egress.agent import AgentRequest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from mendel_api.agent import record
from mendel_api.agent.builder import BUILDER, admit, annotator, person, request_of, stored
from mendel_api.agent.tools import ToolContext
from mendel_api.authoring.types import AgentMode, TurnRole, TurnState
from mendel_api.db import engine, session_scope
from mendel_api.models import (
    AiInvocation,
    PipelineAuthoringSession,
    PipelineAuthoringTurn,
    PipelineDraft,
)
from mendel_api.services import decisions
from mendel_api.settings import settings

log = logging.getLogger(__name__)

PROMPT_ID, PROMPT_VERSION = BUILDER.prompt_id, BUILDER.prompt_version
WHO = BUILDER.who
NO_MODEL = ("No model is configured, so the builder cannot answer. Choose one in "
            "Settings → Models.")


def model_access():
    """The builder agent's model: the talking model (`("builder", "agent")`)."""
    from mendel_api.settings import model_access as access

    return access(*BUILDER.purpose)


def transport_for(access) -> AgentTransport:
    """The seam tests replace: the live transport reaches the provider through LiteLLM."""
    return LiteLLMTransport()


def _wait(seconds: float) -> None:
    import time

    time.sleep(seconds)


def _now() -> datetime:
    return datetime.now(UTC)


def _existing(db, draft_id: str) -> str | None:
    return db.scalar(select(PipelineAuthoringSession.id)
                     .where(PipelineAuthoringSession.draft_id == draft_id))


def start_session(draft_id: str, *, who: str) -> str:
    """A conversation about a draft: one session per draft. Two opens at once make one: the
    unique index refuses the second insert, and it is answered with the winner's."""
    with session_scope() as db:
        existing = _existing(db, draft_id)
        if existing is not None:
            return existing
    session_id = token_hex(16)
    try:
        with session_scope() as db:
            db.add(PipelineAuthoringSession(
                id=session_id, draft_id=draft_id, blueprint={}, registry_digest="",
                row_version=1, created_at=_now(), updated_at=_now(), who=who))
    except IntegrityError:
        with session_scope() as db:
            winner = _existing(db, draft_id)
        if winner is None:
            raise
        return winner
    return session_id


def cache_key(session_id: str) -> str:
    """What the provider is told this conversation is, so its prompt cache finds the prefix of
    the last round (#555): a digest of the session id, the same for every round and turn of one
    session, and saying nothing about the session or the person."""
    return hashlib.sha256(f"comeni-builder:{session_id}".encode()).hexdigest()[:32]


def add_person_turn(session_id: str, text: str, console=None, *,
                    mentions: list[str] | None = None) -> int:
    """The person's words, recorded, and the agent's turn waiting to answer them: its `seq`."""
    with session_scope() as db:
        row = db.get(PipelineAuthoringSession, session_id, with_for_update=True)
        if row is None:
            raise KeyError(session_id)
        last = db.scalar(select(func.max(PipelineAuthoringTurn.seq))
                         .where(PipelineAuthoringTurn.session_id == session_id))
        seq = -1 if last is None else last
        revision = decisions.revision(row.draft_id)
        db.add(PipelineAuthoringTurn(session_id=session_id, seq=seq + 1, role=TurnRole.PERSON,
                                     state=TurnState.ANSWERED, text=text,
                                     base_revision=revision, at=_now()))
        db.add(PipelineAuthoringTurn(session_id=session_id, seq=seq + 2,
                                     role=TurnRole.ASSISTANT, state=TurnState.PENDING,
                                     text="", base_revision=revision, at=_now()))
        row.row_version += 1
    extra = {}
    if console is not None:
        seen = console.block(seq + 1)
        extra = {"console": {k: seen[k] for k in ("run", "console", "shell")}}
    record.PostgresRedisSink(session_id).emit(Said(turn=seq + 1, text=text,
                                                   mentions=list(mentions or []), extra=extra))
    return seq + 2


def conversation(session_id: str, before: int) -> AgentRequest:
    """The record before turn `before`, as the door's declared payload."""
    return request_of(record.typed(session_id, before_turn=before))


def turn_key(session_id: str) -> int:
    """The advisory-lock key a session's turns take: a stable 63-bit number."""
    return int.from_bytes(hashlib.sha256(f"agent_turn:{session_id}".encode()).digest()[:8],
                          "big") >> 1


def answer_key(session_id: str, seq: int) -> int:
    """The advisory-lock key one answer takes while it is being answered: withdrawing the message
    it answers takes the same lock without waiting, so the two never overlap."""
    return int.from_bytes(hashlib.sha256(f"agent_answer:{session_id}:{seq}".encode()).digest()[:8],
                          "big") >> 1


def withdraw(session_id: str, person_seq: int) -> None:
    """Take back a message that waits for its answer: the person's turn, its pending answer and
    their events go. Refused (`MI0232`) once the answer has begun, and for anything that is not a
    waiting message of the person's; `KeyError` when there is no such turn."""
    with session_scope() as db:
        turns = {t.seq: t for t in db.scalars(select(PipelineAuthoringTurn).where(
            PipelineAuthoringTurn.session_id == session_id,
            PipelineAuthoringTurn.seq.in_([person_seq, person_seq + 1]))).all()}
    said, answer = turns.get(person_seq), turns.get(person_seq + 1)
    if said is None:
        raise KeyError(person_seq)
    if said.role != TurnRole.PERSON.value or answer is None \
            or answer.state != TurnState.PENDING.value:
        raise LookupError(coded("MI0232", "only a message still waiting for its answer is "
                                          "withdrawn"))
    with engine.connect() as connection:
        key = {"k": answer_key(session_id, person_seq + 1)}
        if not connection.execute(sa.text("SELECT pg_try_advisory_lock(:k)"), key).scalar():
            raise LookupError(coded("MI0232", "the agent is already answering this message"))
        try:
            record.delete_turn(session_id, person_seq)
            record.delete_turn(session_id, person_seq + 1)
            with session_scope() as db:
                db.execute(sa.delete(PipelineAuthoringTurn).where(
                    PipelineAuthoringTurn.session_id == session_id,
                    PipelineAuthoringTurn.seq.in_([person_seq, person_seq + 1])))
                db.get(PipelineAuthoringSession, session_id).row_version += 1
        finally:
            connection.execute(sa.text("SELECT pg_advisory_unlock(:k)"), key)


def _set_state(session_id: str, seq: int, state: TurnState, invocation: str | None) -> None:
    with session_scope() as db:
        turn = db.scalar(select(PipelineAuthoringTurn).where(
            PipelineAuthoringTurn.session_id == session_id, PipelineAuthoringTurn.seq == seq))
        turn.state = state.value
        if invocation is not None:
            turn.ai_invocation_id = invocation
        db.get(PipelineAuthoringSession, session_id).row_version += 1


def fail(session_id: str, seq: int, text: str) -> None:
    """End the turn `seq` as failed, coded `MI0220`: a call left without a result is recorded as
    failed, so the page stops saying it is working, and offers Retry."""
    flat = [e for e in record.events(session_id) if e["turn"] == seq]
    answered = {e["call_id"] for e in flat if e["kind"] == "tool_result"}
    sink = record.PostgresRedisSink(session_id, kept=stored)
    for e in flat:
        if e["kind"] == "tool_call" and e["call_id"] not in answered:
            sink.emit(ToolReturned(turn=seq, call_id=e["call_id"], name=e["name"], ok=False,
                                   refusal="MI0220", note=e.get("note") or {}))
    sink.emit(Ended(turn=seq, reason=TurnEnd.FAILED, code="MI0220", text=text))
    _set_state(session_id, seq, TurnState.FAILED, None)


class _Invocations:
    """One `ai_invocation` row per model call, as every builder call has; remembers the last."""

    def __init__(self, session_id: str, access, purpose: str = "agent",
                 prompt: tuple[str, str] = (PROMPT_ID, PROMPT_VERSION)) -> None:
        self.session_id, self.access, self.last = session_id, access, None
        self.purpose, self.prompt = purpose, prompt

    def __call__(self, sent: list[dict], reply, failure: str | None) -> None:
        invocation = token_hex(16)
        text = json.dumps(sent, sort_keys=True, default=str)
        usage = getattr(reply, "usage", None)
        with session_scope() as db:
            db.add(AiInvocation(
                id=invocation, agent="builder", purpose=self.purpose,
                model=getattr(self.access, "model", "") or "", prompt_id=self.prompt[0],
                prompt_version=self.prompt[1],
                prompt_digest=hashlib.sha256(text.encode()).hexdigest(), input_digests={
                    "tool_specs": BUILDER.toolset.digest(),
                    "tool_choice": hashlib.sha256(b"auto").hexdigest(),
                },
                temperature=getattr(self.access, "temperature", None),
                state="failed" if failure else "succeeded",
                failure_code=(failure or "")[:16], started_at=_now(), finished_at=_now(),
                input_tokens=getattr(usage, "input_tokens", None),
                output_tokens=getattr(usage, "output_tokens", None),
                cached_tokens=getattr(usage, "cached_tokens", None),
                response=None if reply is None else json.dumps(
                    {"text": reply.text, "calls": [c.model_dump() for c in reply.calls],
                     "tool_choice": reply.tool_choice}),
                session_id=self.session_id))
        self.last = invocation


def run_turn(session_id: str, seq: int, transport: AgentTransport | None = None,
             resume: bool | None = None) -> str:
    """Answer the pending turn `seq`. Returns the turn's final state.

    **One turn per session at a time** (#505). Each message queues a turn, and with more than
    one AI job a worker took the second while the first was still writing to the same draft.
    A session-level advisory lock on its own connection: a later turn waits, then reads the
    earlier one's answer in its history; Postgres releases it if the worker dies."""
    with engine.connect() as connection:
        connection.execute(sa.text("SELECT pg_advisory_lock(:k)"), {"k": turn_key(session_id)})
        # **This answer, begun**: from here the message it answers cannot be withdrawn.
        connection.execute(sa.text("SELECT pg_advisory_lock(:k)"),
                           {"k": answer_key(session_id, seq)})
        try:
            if not _still_waiting(session_id, seq):
                return "withdrawn"
            return _run_turn(session_id, seq, transport, resume)
        finally:
            connection.execute(sa.text("SELECT pg_advisory_unlock(:k)"),
                               {"k": answer_key(session_id, seq)})
            connection.execute(sa.text("SELECT pg_advisory_unlock(:k)"),
                               {"k": turn_key(session_id)})


def _still_waiting(session_id: str, seq: int) -> bool:
    """Whether the turn this job answers is still there: the person may have withdrawn it."""
    with session_scope() as db:
        return db.scalar(select(PipelineAuthoringTurn.id).where(
            PipelineAuthoringTurn.session_id == session_id,
            PipelineAuthoringTurn.seq == seq)) is not None


def _run_turn(session_id: str, seq: int, transport: AgentTransport | None,
              resume: bool | None = None) -> str:
    with session_scope() as session:
        row = session.get(PipelineAuthoringSession, session_id)
        draft_id, mode = row.draft_id, row.mode
    sink = record.PostgresRedisSink(session_id, kept=stored)
    access = model_access()
    if access is None:
        sink.emit(Ended(turn=seq, reason=TurnEnd.FAILED, code="MI0106", text=NO_MODEL))
        _set_state(session_id, seq, TurnState.FAILED, None)
        return TurnState.FAILED.value
    record.clear_stop(session_id)
    transport = transport or transport_for(access)
    if resume is None and _said(session_id, seq) == COMPACT:
        return _compact_on_request(session_id, seq, transport, access, sink)
    if resume is None:
        _compact_if_full(session_id, seq, transport, access, sink)
    invocations = _Invocations(session_id, access)
    agent = ComeniLoop(
        transport, access, BUILDER.toolset,
        max_steps=settings.agent_max_steps, max_tokens=settings.agent_max_tokens,
        cache_key=cache_key(session_id), window=context_window(getattr(access, "model", "") or ""),
        record=invocations, annotate=annotator(session_id),
        admit=admit, person=person, ask_first=mode == AgentMode.ASK_FIRST.value,
        wait=lambda seconds: _wait(seconds))
    ctx = ToolContext(draft_id=draft_id, session_id=session_id, who=WHO,
                      expected_revision=decisions.revision(draft_id))
    since, before = _sequence(draft_id), _file(session_id)
    history = (record.typed(session_id, before_turn=seq + 1) if resume is not None
               else _history_for(session_id, seq))
    ended = agent.run_turn(seq, BUILDER.prompt(), history, ctx, sink,
                           record.RedisControls(session_id), resume=resume)
    if ended is TurnEnd.FAILED and decisions.changes_since(draft_id, since, who=WHO):
        _rebuild_after_failure(session_id, draft_id)
    _say_what_changed(sink, seq, session_id, draft_id, since, before)
    state = {TurnEnd.FAILED: TurnState.FAILED,
             TurnEnd.WAITING: TurnState.WAITING}.get(ended, TurnState.ANSWERED)
    _set_state(session_id, seq, state, invocations.last)
    return state.value


COMPACT = "/compact"
"""What the person types to have the conversation summarised now."""

COMPACTION = Path(__file__).with_name("compaction.md")
COMPACTION_PROMPT = ("builder.compaction.v1", "v1")
FULL = 0.75
"""How full the model's window may be, by the last call's input, before a turn compacts first."""


def _said(session_id: str, seq: int) -> str:
    """The person's words this turn answers."""
    with session_scope() as db:
        return db.scalar(select(PipelineAuthoringTurn.text).where(
            PipelineAuthoringTurn.session_id == session_id,
            PipelineAuthoringTurn.seq == seq - 1)) or ""


def _summary(session_id: str, seq: int, covered: list, transport, access) -> str:
    """One model call through the builder's own door: the covered turns, as history sends them,
    and the summary prompt. Its reply is the summary; an empty one is refused (`MI0234`)."""
    invocations = _Invocations(session_id, access, purpose="compaction", prompt=COMPACTION_PROMPT)
    admit(covered)
    sent = [*history(COMPACTION.read_text(), covered, person=person),
            {"role": "user", "content": "Summarise the conversation above now, as instructed."}]
    try:
        reply = transport.converse(access, sent, [], cache_key=cache_key(session_id))
    except Exception as failure:
        invocations(sent, None, code_of(failure))
        raise
    invocations(sent, reply, None)
    summary = " ".join((reply.text or "").split(" ")).strip()[:6000]
    if not summary:
        raise ValueError(coded("MI0234", "the model's summary was empty"))
    return summary


def _compact(session_id: str, seq: int, last: int, transport, access, sink) -> Compacted | None:
    """Summarise every turn up to `last` and record the summary as the turn `seq`'s."""
    events = record.typed(session_id, before_turn=last + 1)
    if not any(isinstance(e, Said) for e in events):
        return None
    used = next((e for e in reversed(events) if isinstance(e, Used)), None)
    summary = _summary(session_id, seq, events, transport, access)
    compacted = Compacted(turn=seq, summary=summary, first=0, last=last,
                          before=used.input if used else None, after=len(summary) // 4)
    sink.emit(compacted)
    return compacted


def _compact_on_request(session_id: str, seq: int, transport, access, sink) -> str:
    """`/compact`: the conversation summarised, its own words included, and no agent call."""
    try:
        done = _compact(session_id, seq, seq - 1, transport, access, sink)
    except Exception as failure:  # noqa: BLE001 — a summary that fails ends the turn coded
        sink.emit(Ended(turn=seq, reason=TurnEnd.FAILED, code=code_of(failure),
                        text=said_of(failure) if code_of(failure).startswith("MA")
                        else "The conversation could not be summarised. Try again."))
        _set_state(session_id, seq, TurnState.FAILED, None)
        return TurnState.FAILED.value
    sink.emit(Ended(turn=seq, reason=TurnEnd.ANSWERED,
                    text="" if done else "There is nothing to summarise yet."))
    _set_state(session_id, seq, TurnState.ANSWERED, None)
    return TurnState.ANSWERED.value


def _compact_if_full(session_id: str, seq: int, transport, access, sink) -> None:
    """Before a turn answers: if the last call filled more than `FULL` of the model's window,
    summarise everything before the person's new words. A summary that fails is logged and the
    turn answers from the whole conversation."""
    used = next((e for e in reversed(record.typed(session_id, before_turn=seq))
                 if isinstance(e, Used)), None)
    if used is None or not used.window or not used.input or used.input < FULL * used.window:
        return
    try:
        _compact(session_id, seq, seq - 2, transport, access, sink)
    except Exception:  # noqa: BLE001 — the turn goes on without a summary
        log.warning("could not compact %s before turn %s", session_id, seq, exc_info=True)


def _rebuild_after_failure(session_id: str, draft_id: str) -> None:
    """A turn that changed the decisions and then failed built nothing after its change: the
    pipeline is built again, as after a person's change, so the canvas never shows a pipeline the
    decisions no longer describe. A build that fails is logged; the decisions stand."""
    from mendel_api.agent.direct import _rebuild

    try:
        _rebuild(session_id, draft_id, WHO)
    except Exception:  # noqa: BLE001 — the turn has already failed; this one is the log's
        log.warning("could not rebuild %s after a failed turn", session_id, exc_info=True)


def _history_for(session_id: str, seq: int) -> list:
    """What turn `seq` answers from: every earlier turn, and a summary made at its own start."""
    earlier = record.typed(session_id, before_turn=seq)
    made_now = [e for e in record.typed(session_id, before_turn=seq + 1)
                if isinstance(e, Compacted) and e.turn == seq]
    return [*earlier, *made_now]


def _sequence(draft_id: str) -> int:
    with session_scope() as db:
        return db.get(PipelineDraft, draft_id).decision_sequence


def _file(session_id: str) -> str:
    """`pipeline.yml` as the pipeline last built reads (the session's blueprint, which the canvas
    draws); empty before anything was built or when it cannot be read."""
    from mendel_authoring.blueprint import Blueprint
    from mendel_compiler import pipeline_file

    with session_scope() as db:
        stored = db.get(PipelineAuthoringSession, session_id).blueprint
    if not stored:
        return ""
    try:
        return pipeline_file.dump(Blueprint.model_validate(stored).pipeline)
    except Exception:  # noqa: BLE001 — a file that cannot be read is shown as nothing
        log.warning("no pipeline.yml to show for %s", session_id, exc_info=True)
        return ""


def _say_what_changed(sink, seq: int, session_id: str, draft_id: str, since: int,
                      before: str) -> None:
    """**What the turn changed** (step 2, slice 3): the agent's changes to the decisions, each with
    its state before and after, and `pipeline.yml` before and after, as one card. Nothing when it
    changed nothing."""
    changed = decisions.changes_since(draft_id, since, who=WHO)
    if not changed:
        return
    after = _file(session_id)
    lines = list(difflib.ndiff(before.splitlines(), after.splitlines()))
    sink.emit(Card(turn=seq, card="files_changed", body={
        "since": since, "changes": changed, "before": before, "after": after,
        "added": sum(1 for line in lines if line.startswith("+ ")),
        "removed": sum(1 for line in lines if line.startswith("- "))}))


def decline_waiting(session_id: str) -> None:
    """The person wrote while a turn held changes for them (*Ask first*): the held changes are
    declined, recorded as such so the agent reads it, and that turn is over."""
    with session_scope() as db:
        waiting = db.scalars(select(PipelineAuthoringTurn).where(
            PipelineAuthoringTurn.session_id == session_id,
            PipelineAuthoringTurn.state == TurnState.WAITING.value)).all()
        seqs = [t.seq for t in waiting]
    for seq in seqs:
        flat = [e for e in record.events(session_id) if e["turn"] == seq]
        answered = {e["call_id"] for e in flat if e["kind"] == "tool_result"}
        sink = record.PostgresRedisSink(session_id, kept=stored)
        for e in flat:
            if e["kind"] == "tool_call" and e["call_id"] not in answered:
                sink.emit(ToolReturned(turn=seq, call_id=e["call_id"], name=e["name"], ok=False,
                                       refusal=DECLINED, note=e.get("note") or {}))
        sink.emit(Ended(turn=seq, reason=TurnEnd.ANSWERED,
                        text="You wrote instead, so the changes it asked about were not made."))
        _set_state(session_id, seq, TurnState.ANSWERED, None)


async def run_builder_turn(ctx: dict, session_id: str, seq: int, resume: bool | None = None) -> str:
    """The arq job: the turn runs off the event loop, its tools touching the database. `resume`
    goes on from a turn that waited on the person: their changes allowed, or denied."""
    state = await asyncio.to_thread(run_turn, session_id, seq, None, resume)
    return f"{session_id}:{seq}:{state}"

