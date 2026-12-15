"""Compaction by summary (step 2, slice 4): older turns are summarised once and the summary is
kept, recorded and replayed, instead of dropping them."""

import json

import pytest
from comeni_ai.agent import AgentReply, ScriptedAgentTransport
from comeni_ai.agent.events import Used
from comeni_ai.client import ModelUnavailableError, Usage
from comeni_core.diagnostics import coded
from comeni_core.plan.draft import DraftGraph
from mendel_api.agent import conversation, loop
from mendel_api.db import session_scope
from mendel_api.models import AiInvocation
from mendel_api.services import agent_record as record
from mendel_api.services import drafts
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable
from sqlalchemy import select

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")


def _talked(monkeypatch, turns=("first thing", "second thing")) -> str:
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(drafts.create(DraftGraph(), "compact", "ana"), who="ana")
    for words in turns:
        seq = loop.add_person_turn(session_id, words)
        loop.run_turn(session_id, seq, transport=ScriptedAgentTransport(
            [AgentReply(text=f"answered {words}")]))
    return session_id


def _compactions(session_id):
    return [e for e in record.events(loop.conversation_of(session_id)) if e["kind"] == "compaction"]


def test_compact_summarises_the_conversation_and_calls_no_agent(clean, monkeypatch):
    session_id = _talked(monkeypatch)
    seq = loop.add_person_turn(session_id, "/compact")
    script = ScriptedAgentTransport([AgentReply(text="They asked two things; both answered.")])
    assert loop.run_turn(session_id, seq, transport=script) == "answered"
    [sent] = script.sent
    assert "first thing" in json.dumps(sent) and "second thing" in json.dumps(sent)
    assert script.tool_choices == [None]
    [compaction] = _compactions(session_id)
    assert compaction["summary"] == "They asked two things; both answered."
    assert (compaction["first"], compaction["last"]) == (0, seq - 1)
    with session_scope() as db:
        purposes = db.scalars(select(AiInvocation.purpose).where(
            AiInvocation.conversation_id == loop.conversation_of(session_id))).all()
    assert purposes.count("compaction") == 1


def test_the_next_turn_reads_the_summary_in_place_of_what_it_covers(clean, monkeypatch):
    session_id = _talked(monkeypatch)
    compact = loop.add_person_turn(session_id, "/compact")
    loop.run_turn(session_id, compact, transport=ScriptedAgentTransport(
        [AgentReply(text="They asked two things.")]))
    later = loop.add_person_turn(session_id, "and now?")
    script = ScriptedAgentTransport([AgentReply(text="ok")])
    loop.run_turn(session_id, later, transport=script)
    said = [m["content"] for m in script.sent[0] if m["role"] == "user"]
    assert said[0].endswith("They asked two things.")
    assert "first thing" not in json.dumps(script.sent[0]) and "/compact" not in said
    assert said[-1] == "and now?"
    request = loop.conversation(session_id, later + 1)
    assert "They asked two things." in [t.content for t in request.turns], \
        "the door's payload carries the summary it sends"


def test_a_full_context_is_compacted_before_the_turn_answers(clean, monkeypatch):
    session_id = _talked(monkeypatch)
    record.PostgresRedisSink(loop.conversation_of(session_id)).emit(
        Used(turn=3, input=160_000, output=10, cached=None, window=200_000))
    seq = loop.add_person_turn(session_id, "go on")
    script = ScriptedAgentTransport([AgentReply(text="Summary so far."),
                                     AgentReply(text="Going on.")])
    loop.run_turn(session_id, seq, transport=script)
    [compaction] = _compactions(session_id)
    assert compaction["last"] == seq - 2, "the person's new words are not summarised"
    assert compaction["before"] == 160_000
    answer = script.sent[1]
    said = [m["content"] for m in answer if m["role"] == "user"]
    assert said[0].endswith("Summary so far.") and said[-1] == "go on"


def test_a_context_with_room_is_not_compacted(clean, monkeypatch):
    session_id = _talked(monkeypatch)
    record.PostgresRedisSink(loop.conversation_of(session_id)).emit(
        Used(turn=3, input=40_000, output=10, cached=None, window=200_000))
    seq = loop.add_person_turn(session_id, "go on")
    script = ScriptedAgentTransport([AgentReply(text="Going on.")])
    loop.run_turn(session_id, seq, transport=script)
    assert _compactions(session_id) == [] and len(script.sent) == 1


def test_a_compact_that_fails_says_so_and_keeps_the_conversation(clean, monkeypatch):
    session_id = _talked(monkeypatch)
    seq = loop.add_person_turn(session_id, "/compact")

    class Down:
        def converse(self, *a, **k):
            raise ModelUnavailableError(coded("MA0007", "fake: unreachable"))

    assert loop.run_turn(session_id, seq, transport=Down()) == "failed"
    assert _compactions(session_id) == []


def test_an_empty_summary_is_refused(clean, monkeypatch):
    session_id = _talked(monkeypatch)
    seq = loop.add_person_turn(session_id, "/compact")
    assert loop.run_turn(session_id, seq, transport=ScriptedAgentTransport(
        [AgentReply(text="   ")])) == "failed"
    [ended] = [e for e in record.events(loop.conversation_of(session_id))
               if e["kind"] == "turn_end" and e["turn"] == seq]
    assert ended["code"] == "MI0234"


def test_an_automatic_compaction_that_fails_lets_the_turn_answer(clean, monkeypatch):
    session_id = _talked(monkeypatch)
    record.PostgresRedisSink(loop.conversation_of(session_id)).emit(
        Used(turn=3, input=180_000, output=10, cached=None, window=200_000))
    seq = loop.add_person_turn(session_id, "go on")
    usage = Usage(model="fake/test", duration_ms=1, input_tokens=1, output_tokens=1)
    script = ScriptedAgentTransport([AgentReply(text=""),
                                     AgentReply(text="Going on.", usage=usage)])
    assert loop.run_turn(session_id, seq, transport=script) == "answered"
    assert _compactions(session_id) == []
