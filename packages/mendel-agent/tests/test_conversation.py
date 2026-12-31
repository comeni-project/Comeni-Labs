"""The conversation service with a stand-in agent (forge plan, slice 0): every verb runs without
any of the builder's code, so the next agent is a kind and a subject, not a second runner."""

import ast
import threading
import time

import pytest
import sqlalchemy as sa
from comeni_ai.agent import AgentReply, ScriptedAgentTransport, ToolCall
from comeni_ai.agent.describe import AgentDescription
from comeni_ai.agent.tools import Tool, Toolset
from comeni_core.egress.agent import AgentRequest
from fakeredis import FakeRedis
from mendel_agent import conversation, kinds
from mendel_agent.kinds import AgentKind, Mark
from mendel_api.authoring.types import AgentName
from mendel_api.db import engine, session_scope
from mendel_api.models import AiInvocation
from mendel_api.services import agent_record as record
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable
from pydantic import BaseModel
from support.paths import ROOT

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")


class Note(BaseModel):
    text: str


class Nothing(BaseModel):
    pass


class Notes(BaseModel):
    notes: list[str]


class NotesSubject:
    """A subject that is a list in memory, and remembers what it was told about each turn."""

    def __init__(self) -> None:
        self.notes: list[str] = []
        self.seen: list[tuple] = []
        self.calls: list[str | None] = []
        self.call = lambda: None

    def revision(self) -> int:
        return len(self.notes)

    def tool_context(self, who: str, call):
        self.call = call
        return self

    def annotate(self):
        return lambda name, arguments, result: {}

    def before_turn(self) -> Mark:
        return Mark({"count": len(self.notes)})

    def after_turn(self, sink, seq, mark, ended) -> None:
        self.seen.append((seq, mark.data["count"], len(self.notes), ended.value))


def _note(subject: NotesSubject, given: Note) -> Notes:
    subject.notes.append(given.text)
    subject.calls.append(subject.call())
    return Notes(notes=subject.notes)


def _read(subject: NotesSubject, given: Nothing) -> Notes:
    return Notes(notes=subject.notes)


SUBJECT = NotesSubject()
NOTES = AgentKind(
    name=AgentName.BUILDER, title="the notes", description=AgentDescription(
        name="notes", who="notes-agent", door="builder_agent", purpose=("builder", "agent"),
        prompt_path=ROOT / "packages/mendel-agent/src/mendel_agent/compaction.md",
        prompt_id="notes.v1", prompt_version="v1",
        toolset=Toolset([
            Tool("note", "Write a note.", Note, _note, writes=True,
                 done="Did note", doing="Doing note"),
            Tool("read_notes", "Read the notes.", Nothing, _read,
                 done="Did read_notes", doing="Doing read_notes")])),
    kept=lambda event: event, admit=lambda events: None, person=lambda said: said.text,
    request_of=lambda events: AgentRequest(), subject=lambda conversation_id: SUBJECT)


@pytest.fixture
def notes(clean, monkeypatch):
    """A conversation with the stand-in kind, which stands in for every 'builder' row here."""
    SUBJECT.notes.clear()
    SUBJECT.seen.clear()
    SUBJECT.calls.clear()
    monkeypatch.setitem(kinds.KINDS, AgentName.BUILDER.value, NOTES)
    monkeypatch.setattr(conversation, "model_access", lambda kind: object())
    monkeypatch.setattr(record, "redis", lambda: FakeRedis(decode_responses=True))
    return conversation.start(AgentName.BUILDER, "ana")


def _kinds(conversation_id: str) -> list[str]:
    return [e["kind"] for e in record.events(conversation_id)]


def test_a_turn_runs_and_the_subject_sees_before_and_after(notes):
    seq = conversation.add_person_turn(notes, "remember milk")
    script = ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="n", name="note", arguments={"text": "milk"})]),
        AgentReply(text="Noted.")])
    assert conversation.run_turn(notes, seq, transport=script) == "answered"
    assert SUBJECT.notes == ["milk"]
    assert SUBJECT.seen == [(seq, 0, 1, "answered")]
    assert _kinds(notes)[:3] == ["said", "tool_call", "tool_result"]


def test_a_tool_knows_the_model_call_that_asked_for_it(notes):
    """An AI choice names the model call that made it: the call is recorded before its tools run,
    and the subject's context reads it, so a write can carry it (keys and one source)."""
    seq = conversation.add_person_turn(notes, "remember milk")
    script = ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="n", name="note", arguments={"text": "milk"})]),
        AgentReply(text="Noted.")])
    conversation.run_turn(notes, seq, transport=script)
    with session_scope() as db:
        first = db.scalars(sa.select(AiInvocation.id).where(AiInvocation.conversation_id == notes)
                           .order_by(AiInvocation.started_at)).first()
    assert first is not None and SUBJECT.calls == [first]


def test_ask_first_waits_and_resume_goes_on(notes):
    conversation.set_mode(notes, "ask_first")
    seq = conversation.add_person_turn(notes, "remember milk")
    held = ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="n", name="note", arguments={"text": "milk"})])])
    assert conversation.run_turn(notes, seq, transport=held) == "waiting"
    assert SUBJECT.notes == []
    assert any(e["kind"] == "card" and e["card"] == "permission"
               for e in record.events(notes))
    goes_on = ScriptedAgentTransport([AgentReply(text="Noted.")])
    assert conversation.run_turn(notes, seq, transport=goes_on, resume=True) == "answered"
    assert SUBJECT.notes == ["milk"]


def test_withdraw_is_refused_once_the_answer_has_begun(notes):
    seq = conversation.add_person_turn(notes, "remember milk")
    with engine.connect() as other:
        key = {"k": conversation.answer_key(notes, seq)}
        other.execute(sa.text("SELECT pg_advisory_lock(:k)"), key)
        try:
            with pytest.raises(LookupError, match="MI0232"):
                conversation.withdraw(notes, seq - 1)
        finally:
            other.execute(sa.text("SELECT pg_advisory_unlock(:k)"), key)
    conversation.withdraw(notes, seq - 1)
    assert record.events(notes) == []


def test_two_turns_of_one_conversation_do_not_overlap(notes):
    seq = conversation.add_person_turn(notes, "hello")
    done: list[str] = []
    with engine.connect() as other:
        key = {"k": conversation.turn_key(notes)}
        other.execute(sa.text("SELECT pg_advisory_lock(:k)"), key)
        worker = threading.Thread(target=lambda: done.append(conversation.run_turn(
            notes, seq, transport=ScriptedAgentTransport([AgentReply(text="Hi.")]))))
        worker.start()
        time.sleep(0.5)
        assert done == [], "the turn waits while another holds the conversation"
        other.execute(sa.text("SELECT pg_advisory_unlock(:k)"), key)
    worker.join(timeout=10)
    assert done == ["answered"]


def test_compact_summarises_through_the_kinds_door(notes):
    first = conversation.add_person_turn(notes, "hello")
    conversation.run_turn(notes, first, transport=ScriptedAgentTransport([AgentReply(text="Hi.")]))
    later = conversation.add_person_turn(notes, conversation.COMPACT)
    summary = ScriptedAgentTransport([AgentReply(text="They said hello.")])
    assert conversation.run_turn(notes, later, transport=summary) == "answered"
    [compacted] = [e for e in record.events(notes) if e["kind"] == "compaction"]
    assert compacted["summary"] == "They said hello."
    with session_scope() as db:
        purposes = sorted(db.scalars(sa.select(AiInvocation.purpose).where(
            AiInvocation.conversation_id == notes)).all())
        prompts = set(db.scalars(sa.select(AiInvocation.prompt_id).where(
            AiInvocation.conversation_id == notes)).all())
    assert purposes == ["agent", "compaction"]
    assert "builder.compaction.v1" in prompts


class Broken:
    def converse(self, *args, **kwargs):
        raise RuntimeError("the provider fell over")


def test_a_failed_turn_ends_failed_and_the_subject_still_sees_it(notes):
    seq = conversation.add_person_turn(notes, "hello")
    assert conversation.run_turn(notes, seq, transport=Broken()) == "failed"
    [ended] = [e for e in record.events(notes) if e["kind"] == "turn_end"]
    assert ended["reason"] == "failed"
    assert SUBJECT.seen == [(seq, 0, 0, "failed")]


SERVICE = ("conversation.py", "kinds.py")
BUILDER_ONLY = ("mendel_agent.builder", "mendel_agent.draft", "mendel_agent.chat",
                "mendel_agent.direct", "mendel_agent.loop", "mendel_api.services.decisions")


def test_the_service_imports_nothing_of_the_builder():
    folder = ROOT / "packages/mendel-agent/src/mendel_agent"
    found = []
    for name in SERVICE:
        tree = ast.parse((folder / name).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module, *(f"{node.module}.{a.name}" for a in node.names)]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            found += [(name, n) for n in names if n.startswith(BUILDER_ONLY)]
    assert found == [], f"the conversation service imports the builder's code: {found}"


def test_a_withdrawn_messages_turn_numbers_are_not_reused(notes):
    """Final review, minor 5: a message sent right after a withdraw took the withdrawn one's turn
    number, and so its job id; with the old job still running, the new one was refused as a
    duplicate and waited for the sweep."""
    withdrawn = conversation.add_person_turn(notes, "never mind")
    conversation.withdraw(notes, withdrawn - 1)
    assert conversation.add_person_turn(notes, "this instead") == withdrawn + 2


# ── a turn ends when it said it did (audit 5, item 2) ─────────────────────────────────────


def test_a_turn_past_its_deadline_ends_failed_without_another_model_call(notes, monkeypatch):
    """arq's timeout cancels only the coroutine; the turn's thread went on calling the model.
    The turn now reads its own deadline before each step."""
    seq = conversation.add_person_turn(notes, "remember milk")
    script = ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="n", name="note", arguments={"text": "milk"})]),
        AgentReply(text="Noted.")])
    clock = iter([0.0, 0.0] + [10_000.0] * 50)
    monkeypatch.setattr(conversation, "_clock", lambda: next(clock))
    assert conversation.run_turn(notes, seq, transport=script) == "failed"
    [ended] = [e for e in record.events(notes) if e["kind"] == "turn_end"]
    assert ended["code"] == "MI0237"
    assert len(script.sent) == 1


def test_a_finished_turn_is_not_overwritten(notes):
    seq = conversation.add_person_turn(notes, "hello")
    assert conversation.run_turn(notes, seq, transport=Broken()) == "failed"
    conversation.set_state(notes, seq, conversation.TurnState.ANSWERED, None)
    assert [t["state"] for t in conversation.turn_states(notes)
            if t["role"] == "assistant"] == ["failed"]


def test_sweep_leaves_a_turn_alone_when_redis_cannot_say(notes, monkeypatch):
    import asyncio

    from mendel_api import jobs

    conversation.add_person_turn(notes, "hello")
    monkeypatch.setattr(conversation, "GRACE_SECONDS", -1)

    async def _cannot_say(job_id, queue):
        return None

    monkeypatch.setattr(jobs, "running", _cannot_say)
    asyncio.run(conversation.sweep(notes))
    assert [t["state"] for t in conversation.turn_states(notes)
            if t["role"] == "assistant"] == ["pending"]


def test_a_deadline_passed_while_the_reply_streams_is_coded_as_the_deadline(notes, monkeypatch):
    """The stream's own stop check sits inside the provider call, whose `except Exception`
    turned the deadline into "the AI did not answer" (review of audit 5)."""
    seq = conversation.add_person_turn(notes, "hello")
    script = ScriptedAgentTransport([AgentReply(text="Hello there.")],
                                    deltas=[["Hel", "lo there."]])
    clock = iter([0.0, 0.0, 0.0] + [10_000.0] * 50)
    monkeypatch.setattr(conversation, "_clock", lambda: next(clock))
    assert conversation.run_turn(notes, seq, transport=script) == "failed"
    [ended] = [e for e in record.events(notes) if e["kind"] == "turn_end"]
    assert ended["code"] == "MI0237"
