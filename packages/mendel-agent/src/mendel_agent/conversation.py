"""Conversations with an agent (forge plan, slice 0): one service for every agent kind.

The turn itself is `comeni_ai.agent.loop.ComeniLoop`, run with the kind's description. What is
here is around it: one turn per conversation at a time, the record (`record.py`: events in
Postgres, published on Redis), one `ai_invocation` row per model call, the turn row's state,
queueing, withdraw, retry, *Ask first* and compaction. A failure fails the turn with its code; a
turn never stays pending.

**Nothing here knows what a conversation is about.** That is its kind's (`kinds.py`): the
builder's draft, a forge proposal. `tests/agent/test_conversation.py` runs every verb with a
stand-in kind, and pins that this module imports nothing of the builder's.
"""

import asyncio
import hashlib
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_hex

import sqlalchemy as sa
from comeni_ai.agent import AgentTransport
from comeni_ai.agent.events import Compacted, Ended, Said, ToolReturned, TurnEnd, Used
from comeni_ai.agent.history import messages as history
from comeni_ai.agent.loop import DECLINED, ComeniLoop, code_of, said_of
from comeni_ai.client import LiteLLMTransport, context_window
from comeni_core.diagnostics import coded
from comeni_core.egress.agent import AgentRequest
from mendel_api import jobs
from mendel_api.authoring.types import AgentMode, AgentName, TurnRole, TurnState
from mendel_api.db import engine, session_scope
from mendel_api.models import AgentConversation, AgentTurn, AiInvocation
from mendel_api.services import agent_record as record
from mendel_api.settings import settings
from sqlalchemy import select

from mendel_agent.kinds import AgentKind, kind_of

log = logging.getLogger(__name__)

COMPACT = "/compact"
"""What the person types to have the conversation summarised now."""
COMPACTION = Path(__file__).with_name("compaction.md")
FULL = 0.75
"""How full the model's window may be, by the last call's input, before a turn compacts first."""
GRACE_SECONDS = 60
"""How long a pending turn waits for its job before a missing job means the worker died."""
JOB = "run_agent_turn"


def _now() -> datetime:
    return datetime.now(UTC)


def model_access(kind: AgentKind):
    """The kind's model, chosen by its (agent, purpose)."""
    from mendel_api.settings import model_access as access

    return access(*kind.description.purpose)


def transport_for(access) -> AgentTransport:
    """The seam tests replace: the live transport reaches the provider through LiteLLM."""
    return LiteLLMTransport()


def _wait(seconds: float) -> None:
    import time

    time.sleep(seconds)


def kind_of_conversation(conversation_id: str) -> AgentKind:
    with session_scope() as db:
        row = db.get(AgentConversation, conversation_id)
        if row is None:
            raise KeyError(conversation_id)
        return kind_of(row.agent)


def start(agent: AgentName, who: str, conversation_id: str | None = None) -> str:
    """A new conversation with `agent`; its id."""
    conversation_id = conversation_id or token_hex(16)
    with session_scope() as db:
        db.add(AgentConversation(id=conversation_id, agent=agent.value,
                                 mode=AgentMode.REVIEW_AFTER.value, row_version=1, who=who,
                                 created_at=_now()))
    return conversation_id


def _bump(db, conversation_id: str) -> None:
    db.get(AgentConversation, conversation_id).row_version += 1


def cache_key(conversation_id: str) -> str:
    """What the provider is told this conversation is, so its prompt cache finds the prefix of
    the last round (#555): a digest of the agent and the id, the same for every round and turn,
    and saying nothing about the conversation or the person."""
    agent = kind_of_conversation(conversation_id).name.value
    return hashlib.sha256(f"comeni-{agent}:{conversation_id}".encode()).hexdigest()[:32]


def add_person_turn(conversation_id: str, text: str, *, revision: int = 0,
                    mentions: list[str] | None = None, extra: dict | None = None) -> int:
    """The person's words, recorded, and the agent's turn waiting to answer them: its `seq`."""
    with session_scope() as db:
        row = db.get(AgentConversation, conversation_id, with_for_update=True)
        if row is None:
            raise KeyError(conversation_id)
        seq = row.turn_seq
        row.turn_seq = seq + 2
        db.add(AgentTurn(conversation_id=conversation_id, seq=seq + 1, role=TurnRole.PERSON,
                         state=TurnState.ANSWERED, text=text, base_revision=revision, at=_now()))
        db.add(AgentTurn(conversation_id=conversation_id, seq=seq + 2, role=TurnRole.ASSISTANT,
                         state=TurnState.PENDING, text="", base_revision=revision, at=_now()))
        row.row_version += 1
    kind = kind_of_conversation(conversation_id)
    record.PostgresRedisSink(conversation_id, kept=kind.kept).emit(
        Said(turn=seq + 1, text=text, mentions=list(mentions or []), extra=dict(extra or {})))
    return seq + 2


def conversation(conversation_id: str, before: int) -> AgentRequest:
    """The record before turn `before`, as the door's declared payload."""
    kind = kind_of_conversation(conversation_id)
    return kind.request_of(record.typed(conversation_id, before_turn=before))


def turn_key(conversation_id: str) -> int:
    """The advisory-lock key a conversation's turns take: a stable 63-bit number."""
    return int.from_bytes(hashlib.sha256(f"agent_turn:{conversation_id}".encode()).digest()[:8],
                          "big") >> 1


def answer_key(conversation_id: str, seq: int) -> int:
    """The advisory-lock key one answer takes while it is being answered: withdrawing the message
    it answers takes the same lock without waiting, so the two never overlap."""
    return int.from_bytes(
        hashlib.sha256(f"agent_answer:{conversation_id}:{seq}".encode()).digest()[:8],
        "big") >> 1


def _turn(db, conversation_id: str, seq: int) -> AgentTurn | None:
    return db.scalar(select(AgentTurn).where(AgentTurn.conversation_id == conversation_id,
                                             AgentTurn.seq == seq))


def withdraw(conversation_id: str, person_seq: int) -> None:
    """Take back a message that waits for its answer: the person's turn, its pending answer and
    their events go. Refused (`MI0232`) once the answer has begun, and for anything that is not a
    waiting message of the person's; `KeyError` when there is no such turn."""
    with engine.connect() as connection:
        key = {"k": answer_key(conversation_id, person_seq + 1)}
        if not connection.execute(sa.text("SELECT pg_try_advisory_lock(:k)"), key).scalar():
            raise LookupError(coded("MI0232", "the agent is already answering this message"))
        try:
            # **Read under the lock** (final review, minor 4): an answer that finished between a
            # read made before it and the lock would otherwise be deleted.
            _check_withdrawable(conversation_id, person_seq)
            record.delete_turn(conversation_id, person_seq)
            record.delete_turn(conversation_id, person_seq + 1)
            with session_scope() as db:
                db.execute(sa.delete(AgentTurn).where(
                    AgentTurn.conversation_id == conversation_id,
                    AgentTurn.seq.in_([person_seq, person_seq + 1])))
                _bump(db, conversation_id)
        finally:
            connection.execute(sa.text("SELECT pg_advisory_unlock(:k)"), key)


def _check_withdrawable(conversation_id: str, person_seq: int) -> None:
    with session_scope() as db:
        turns = {t.seq: t for t in db.scalars(select(AgentTurn).where(
            AgentTurn.conversation_id == conversation_id,
            AgentTurn.seq.in_([person_seq, person_seq + 1]))).all()}
    said, answer = turns.get(person_seq), turns.get(person_seq + 1)
    if said is None:
        raise KeyError(person_seq)
    if said.role != TurnRole.PERSON.value or answer is None \
            or answer.state != TurnState.PENDING.value:
        raise LookupError(coded("MI0232", "only a message still waiting for its answer is "
                                          "withdrawn"))


_FINISHED = (TurnState.ANSWERED.value, TurnState.FAILED.value)


def set_state(conversation_id: str, seq: int, state: TurnState, invocation: str | None) -> None:
    """**A finished turn stays finished** (audit 5): a turn's thread that outlived its job, or a
    sweep that failed it, must not be written over by the other."""
    with session_scope() as db:
        turn = _turn(db, conversation_id, seq)
        if turn.state in _FINISHED:
            log.warning("turn %s/%s is already %s; not moved to %s", conversation_id, seq,
                        turn.state, state.value)
            return
        turn.state = state.value
        if invocation is not None:
            turn.ai_invocation_id = invocation
        _bump(db, conversation_id)


def _end_open_calls(conversation_id: str, seq: int, refusal: str, sink) -> None:
    """A call the turn left without a result gets one, refused with `refusal`."""
    flat = [e for e in record.events(conversation_id) if e["turn"] == seq]
    answered = {e["call_id"] for e in flat if e["kind"] == "tool_result"}
    for e in flat:
        if e["kind"] == "tool_call" and e["call_id"] not in answered:
            sink.emit(ToolReturned(turn=seq, call_id=e["call_id"], name=e["name"], ok=False,
                                   refusal=refusal, note=e.get("note") or {}))


def fail(conversation_id: str, seq: int, text: str) -> None:
    """End the turn `seq` as failed, coded `MI0220`: a call left without a result is recorded as
    failed, so the page stops saying it is working, and offers Retry."""
    sink = record.PostgresRedisSink(conversation_id,
                                    kept=kind_of_conversation(conversation_id).kept)
    _end_open_calls(conversation_id, seq, "MI0220", sink)
    sink.emit(Ended(turn=seq, reason=TurnEnd.FAILED, code="MI0220", text=text))
    set_state(conversation_id, seq, TurnState.FAILED, None)


def decline_waiting(conversation_id: str) -> None:
    """The person wrote while a turn held changes for them (*Ask first*): the held changes are
    declined, recorded as such so the agent reads it, and that turn is over."""
    with session_scope() as db:
        seqs = [t.seq for t in db.scalars(select(AgentTurn).where(
            AgentTurn.conversation_id == conversation_id,
            AgentTurn.state == TurnState.WAITING.value)).all()]
    if not seqs:
        return
    sink = record.PostgresRedisSink(conversation_id,
                                    kept=kind_of_conversation(conversation_id).kept)
    for seq in seqs:
        _end_open_calls(conversation_id, seq, DECLINED, sink)
        sink.emit(Ended(turn=seq, reason=TurnEnd.ANSWERED,
                        text="You wrote instead, so the changes it asked about were not made."))
        set_state(conversation_id, seq, TurnState.ANSWERED, None)


class _Invocations:
    """One `ai_invocation` row per model call; remembers the last."""

    def __init__(self, conversation_id: str, kind: AgentKind, access, purpose: str = "agent",
                 prompt: tuple[str, str] | None = None) -> None:
        self.conversation_id, self.kind, self.access = conversation_id, kind, access
        self.last = None
        self.purpose = purpose
        self.prompt = prompt or (kind.description.prompt_id, kind.description.prompt_version)

    def __call__(self, sent: list[dict], reply, failure: str | None) -> None:
        invocation = token_hex(16)
        text = json.dumps(sent, sort_keys=True, default=str)
        usage = getattr(reply, "usage", None)
        with session_scope() as db:
            db.add(AiInvocation(
                id=invocation, agent=self.kind.name.value, purpose=self.purpose,
                model=getattr(self.access, "model", "") or "", prompt_id=self.prompt[0],
                prompt_version=self.prompt[1],
                prompt_digest=hashlib.sha256(text.encode()).hexdigest(), input_digests={
                    "tool_specs": self.kind.description.toolset.digest(),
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
                conversation_id=self.conversation_id))
        self.last = invocation


def run_turn(conversation_id: str, seq: int, transport: AgentTransport | None = None,
             resume: bool | None = None) -> str:
    """Answer the pending turn `seq`. Returns the turn's final state.

    **One turn per conversation at a time** (#505). Each message queues a turn, and with more
    than one AI job a worker took the second while the first was still writing. An advisory
    lock on its own connection: a later turn waits, then reads the earlier one's answer in its
    history; Postgres releases it if the worker dies."""
    with engine.connect() as connection:
        connection.execute(sa.text("SELECT pg_advisory_lock(:k)"),
                           {"k": turn_key(conversation_id)})
        # **This answer, begun**: from here the message it answers cannot be withdrawn.
        connection.execute(sa.text("SELECT pg_advisory_lock(:k)"),
                           {"k": answer_key(conversation_id, seq)})
        try:
            if not _still_waiting(conversation_id, seq):
                return "withdrawn"
            return _run_turn(conversation_id, seq, transport, resume)
        finally:
            connection.execute(sa.text("SELECT pg_advisory_unlock(:k)"),
                               {"k": answer_key(conversation_id, seq)})
            connection.execute(sa.text("SELECT pg_advisory_unlock(:k)"),
                               {"k": turn_key(conversation_id)})


def _still_waiting(conversation_id: str, seq: int) -> bool:
    """Whether the turn this job answers is still there: the person may have withdrawn it."""
    with session_scope() as db:
        return _turn(db, conversation_id, seq) is not None


_clock = time.monotonic

DEADLINE_MARGIN_SECONDS = 60
"""How long before the AI job's timeout a turn stops itself, so it ends coded and recorded
rather than cancelled under its thread."""


class _TimedOut(BaseException):
    """The turn reached its deadline. A `BaseException`, so the provider call's own
    `except Exception` does not record it as the AI not answering (review of audit 5)."""


class _Deadline:
    """The person's Stop, and the turn's own clock: read before each step and each streamed
    piece, which is where the loop already looks."""

    def __init__(self, controls, at: float) -> None:
        self.controls = controls
        self.at = at

    def stopped(self) -> bool:
        if _clock() > self.at:
            raise _TimedOut
        return self.controls.stopped()


def _run_turn(conversation_id: str, seq: int, transport: AgentTransport | None,
              resume: bool | None = None) -> str:
    # From the start: compaction is a model call inside the same AI job.
    deadline = _clock() + settings.ai_job_timeout_seconds - DEADLINE_MARGIN_SECONDS
    with session_scope() as db:
        row = db.get(AgentConversation, conversation_id)
        mode, kind = row.mode, kind_of(row.agent)
    subject = kind.subject(conversation_id)
    sink = record.PostgresRedisSink(conversation_id, kept=kind.kept)
    access = model_access(kind)
    if access is None:
        sink.emit(Ended(turn=seq, reason=TurnEnd.FAILED, code="MI0106", text=(
            f"No model is configured, so {kind.title} cannot answer. Choose one in "
            "Settings → Models.")))
        set_state(conversation_id, seq, TurnState.FAILED, None)
        return TurnState.FAILED.value
    record.clear_stop(conversation_id)
    transport = transport or transport_for(access)
    if resume is None and said(conversation_id, seq) == COMPACT:
        return _compact_on_request(conversation_id, seq, kind, transport, access, sink)
    if resume is None:
        _compact_if_full(conversation_id, seq, kind, transport, access, sink)
    invocations = _Invocations(conversation_id, kind, access)
    agent = ComeniLoop(
        transport, access, kind.description.toolset,
        max_steps=settings.agent_max_steps, max_tokens=settings.agent_max_tokens,
        cache_key=cache_key(conversation_id),
        window=context_window(getattr(access, "model", "") or ""),
        record=invocations, annotate=subject.annotate(),
        admit=kind.admit, person=kind.person, ask_first=mode == AgentMode.ASK_FIRST.value,
        wait=lambda seconds: _wait(seconds))
    mark = subject.before_turn()
    events = (record.typed(conversation_id, before_turn=seq + 1) if resume is not None
              else _history_for(conversation_id, seq))
    controls = _Deadline(record.RedisControls(conversation_id), deadline)
    try:
        ended = agent.run_turn(seq, kind.description.prompt(), events,
                               subject.tool_context(kind.description.who,
                                                    lambda: invocations.last), sink, controls,
                               resume=resume)
    except _TimedOut:
        _end_open_calls(conversation_id, seq, "MI0237", sink)
        sink.emit(Ended(turn=seq, reason=TurnEnd.FAILED, code="MI0237", text=(
            f"{kind.title.capitalize()} took too long and was stopped. Try again, or ask for "
            "less at once.")))
        ended = TurnEnd.FAILED
    subject.after_turn(sink, seq, mark, ended)
    state = {TurnEnd.FAILED: TurnState.FAILED,
             TurnEnd.WAITING: TurnState.WAITING}.get(ended, TurnState.ANSWERED)
    set_state(conversation_id, seq, state, invocations.last)
    return state.value


def said(conversation_id: str, seq: int) -> str:
    """The person's words the turn `seq` answers."""
    with session_scope() as db:
        return db.scalar(select(AgentTurn.text).where(
            AgentTurn.conversation_id == conversation_id, AgentTurn.seq == seq - 1)) or ""


def _summary(conversation_id: str, covered: list, kind: AgentKind, transport, access) -> str:
    """One model call through the kind's own door: the covered turns, as history sends them, and
    the summary prompt. Its reply is the summary; an empty one is refused (`MI0234`)."""
    invocations = _Invocations(conversation_id, kind, access, purpose="compaction",
                               prompt=(f"{kind.name.value}.compaction.v1", "v1"))
    kind.admit(covered)
    sent = [*history(COMPACTION.read_text(), covered, person=kind.person),
            {"role": "user", "content": "Summarise the conversation above now, as instructed."}]
    try:
        reply = transport.converse(access, sent, [], cache_key=cache_key(conversation_id))
    except Exception as failure:
        invocations(sent, None, code_of(failure))
        raise
    invocations(sent, reply, None)
    summary = " ".join((reply.text or "").split(" ")).strip()[:6000]
    if not summary:
        raise ValueError(coded("MI0234", "the model's summary was empty"))
    return summary


def _compact(conversation_id: str, seq: int, last: int, kind: AgentKind, transport, access,
             sink) -> Compacted | None:
    """Summarise every turn up to `last` and record the summary as the turn `seq`'s."""
    events = record.typed(conversation_id, before_turn=last + 1)
    if not any(isinstance(e, Said) for e in events):
        return None
    used = next((e for e in reversed(events) if isinstance(e, Used)), None)
    summary = _summary(conversation_id, events, kind, transport, access)
    compacted = Compacted(turn=seq, summary=summary, first=0, last=last,
                          before=used.input if used else None, after=len(summary) // 4)
    sink.emit(compacted)
    return compacted


def _compact_on_request(conversation_id: str, seq: int, kind: AgentKind, transport, access,
                        sink) -> str:
    """`/compact`: the conversation summarised, its own words included, and no agent call."""
    try:
        done = _compact(conversation_id, seq, seq - 1, kind, transport, access, sink)
    except Exception as failure:  # noqa: BLE001 — a summary that fails ends the turn coded
        sink.emit(Ended(turn=seq, reason=TurnEnd.FAILED, code=code_of(failure),
                        text=said_of(failure) if code_of(failure).startswith("MA")
                        else "The conversation could not be summarised. Try again."))
        set_state(conversation_id, seq, TurnState.FAILED, None)
        return TurnState.FAILED.value
    sink.emit(Ended(turn=seq, reason=TurnEnd.ANSWERED,
                    text="" if done else "There is nothing to summarise yet."))
    set_state(conversation_id, seq, TurnState.ANSWERED, None)
    return TurnState.ANSWERED.value


def _compact_if_full(conversation_id: str, seq: int, kind: AgentKind, transport, access,
                     sink) -> None:
    """Before a turn answers: if the last call filled more than `FULL` of the model's window,
    summarise everything before the person's new words. A summary that fails is logged and the
    turn answers from the whole conversation."""
    used = next((e for e in reversed(record.typed(conversation_id, before_turn=seq))
                 if isinstance(e, Used)), None)
    if used is None or not used.window or not used.input or used.input < FULL * used.window:
        return
    try:
        _compact(conversation_id, seq, seq - 2, kind, transport, access, sink)
    except Exception:  # noqa: BLE001 — the turn goes on without a summary
        log.warning("could not compact %s before turn %s", conversation_id, seq, exc_info=True)


def _history_for(conversation_id: str, seq: int) -> list:
    """What turn `seq` answers from: every earlier turn, and a summary made at its own start."""
    earlier = record.typed(conversation_id, before_turn=seq)
    made_now = [e for e in record.typed(conversation_id, before_turn=seq + 1)
                if isinstance(e, Compacted) and e.turn == seq]
    return [*earlier, *made_now]


# --- Verbs the routes call -----------------------------------------------------------------

def job_id(conversation_id: str, seq: int) -> str:
    return f"agent:{conversation_id}:{seq}"


async def queue(conversation_id: str, seq: int, resume: bool | None = None) -> bool:
    """The agent's turn, queued for the AI worker; `resume` goes on from a turn that waited.
    **A turn that cannot be queued fails at once** (#463 review): left pending, it would wait for
    a job that never comes, the page would say it is working, and Retry would not be offered."""
    args = (conversation_id, seq) if resume is None else (conversation_id, seq, resume)
    try:
        return await jobs.enqueue(JOB, *args, job_id=job_id(conversation_id, seq),
                                  queue=jobs.AI_QUEUE)
    except Exception:  # noqa: BLE001 — any queue failure ends the turn, coded
        log.exception("agent turn %s:%s could not be queued", conversation_id, seq)
        title = kind_of_conversation(conversation_id).title
        fail(conversation_id, seq, f"{title.capitalize()} could not "
                                   f"{'go on with' if resume is not None else 'start working on'}"
                                   " this. Try again.")
        return False


async def say(conversation_id: str, text: str, *, revision: int = 0,
              mentions: list[str] | None = None, extra: dict | None = None) -> tuple[int, bool]:
    """The person's words, and the agent's turn queued. *Ask first*: writing instead of answering
    a waiting card declines its changes."""
    decline_waiting(conversation_id)
    seq = add_person_turn(conversation_id, text, revision=revision, mentions=mentions,
                          extra=extra)
    return seq, await queue(conversation_id, seq)


def _assistant_turn(db, conversation_id: str, seq: int) -> AgentTurn:
    turn = _turn(db, conversation_id, seq)
    if turn is None or turn.role != TurnRole.ASSISTANT.value:
        raise KeyError(seq)
    return turn


async def permit(conversation_id: str, seq: int, allow: bool) -> bool:
    """The person allows or denies the changes a waiting turn holds (*Ask first*): the turn goes
    on as a new job. Refused for a turn that is not waiting (`MI0235`)."""
    with session_scope() as db:
        turn = _assistant_turn(db, conversation_id, seq)
        if turn.state != TurnState.WAITING.value:
            raise LookupError(coded("MI0235", "this turn is not waiting for permission"))
        turn.state = TurnState.PENDING.value
        _bump(db, conversation_id)
    return await queue(conversation_id, seq, allow)


def set_mode(conversation_id: str, mode: str) -> None:
    """Whether the agent asks before it changes anything (*Ask first*) or not."""
    with session_scope() as db:
        row = db.get(AgentConversation, conversation_id)
        if row is None:
            raise KeyError(conversation_id)
        row.mode = AgentMode(mode).value
        row.row_version += 1


def changed_something(conversation_id: str, seq: int) -> bool:
    """Whether turn `seq` recorded a change that worked: a writing tool's successful result."""
    toolset = kind_of_conversation(conversation_id).description.toolset
    return any(e["kind"] == "tool_result" and e["turn"] == seq and e["ok"]
               and (tool := toolset.get(e["name"])) is not None and tool.writes
               for e in record.events(conversation_id))


async def retry(conversation_id: str, seq: int) -> bool:
    """A failed turn, asked again. Refused for a turn that is not failed (`MI0203`)."""
    with session_scope() as db:
        turn = _assistant_turn(db, conversation_id, seq)
        if turn.state != TurnState.FAILED.value:
            raise LookupError(coded("MI0203", "only a turn that failed is retried"))
        turn.state = TurnState.PENDING.value
        _bump(db, conversation_id)
    if changed_something(conversation_id, seq):
        # **A turn that already changed something goes on** from where it failed, its record
        # kept: asking again from scratch would lose the account of a change that stays applied.
        return await queue(conversation_id, seq, False)
    # One that changed nothing is asked again from its person's words.
    record.delete_turn(conversation_id, seq)
    return await queue(conversation_id, seq)


async def sweep(conversation_id: str) -> None:
    """**A turn whose worker died is failed, not left pending** (#463 review): past the grace
    period, a pending turn with no job queued or running ends coded `MI0220`, so the page stops
    polling and offers Retry."""
    with session_scope() as db:
        pending = db.scalars(select(AgentTurn).where(
            AgentTurn.conversation_id == conversation_id,
            AgentTurn.role == TurnRole.ASSISTANT.value,
            AgentTurn.state == TurnState.PENDING.value)).all()
        stale = [t.seq for t in pending if _now() - t.at > timedelta(seconds=GRACE_SECONDS)]
    for seq in stale:
        # `None`: Redis cannot say, so a turn that may be running is left alone.
        if await jobs.running(job_id(conversation_id, seq), jobs.AI_QUEUE) is False:
            title = kind_of_conversation(conversation_id).title
            fail(conversation_id, seq, f"{title.capitalize()} stopped before it finished. "
                                       "Try again.")


def turn_states(conversation_id: str) -> list[dict]:
    with session_scope() as db:
        rows = db.execute(select(AgentTurn.role, AgentTurn.state)
                          .where(AgentTurn.conversation_id == conversation_id)).all()
        return [{"role": r.role, "state": r.state} for r in rows]


def working(turns: list[dict]) -> bool:
    return any(t["role"] == "assistant" and t["state"] == "pending" for t in turns)


async def run_agent_turn(ctx: dict, conversation_id: str, seq: int,
                         resume: bool | None = None) -> str:
    """The arq job: the turn runs off the event loop, its tools touching the database. `resume`
    goes on from a turn that waited on the person: their changes allowed, or denied."""
    state = await asyncio.to_thread(run_turn, conversation_id, seq, None, resume)
    return f"{conversation_id}:{seq}:{state}"
