"""Ask first (step 2, slice 5): in that mode the agent's changes wait for the person."""

import pytest
from comeni_ai.agent import AgentReply, ScriptedAgentTransport, ToolCall
from comeni_core.plan.draft import DraftGraph
from fastapi.testclient import TestClient
from mendel_api import jobs
from mendel_api.agent import chat, conversation, loop
from mendel_api.main import create_app
from mendel_api.services import agent_record as record
from mendel_api.services import decisions, drafts
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable
from mendel_resolver.goal import Goal
from support.example import example_mapping

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

HISAT2 = "nf-core/hisat2/align@2.2.2"
BASE = "/api/pipeline/authoring"


@pytest.fixture
def queued(monkeypatch):
    calls = []

    async def enqueue(name, *args, **kwargs):
        calls.append((name, args))
        return True

    monkeypatch.setattr(jobs, "enqueue", enqueue)
    return calls


def _asking_session(monkeypatch) -> tuple[str, str]:
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    draft = drafts.create(DraftGraph(), "ask first", "ana")
    decisions.import_goal(draft, Goal.model_validate(example_mapping()), who="ana")
    session_id = loop.start_session(draft, who="ana")
    chat.set_mode(session_id, "ask_first")
    return draft, session_id


def _choose() -> AgentReply:
    return AgentReply(calls=[
        ToolCall(id="r", name="read_goal", arguments={}),
        ToolCall(id="c", name="choose_tool", arguments={
            "type_id": "alignment.bam", "contract": HISAT2, "because": "little memory"})])


def _producers(draft):
    return [(p.contract, p.by) for p in decisions.read(draft).producers]


def test_a_change_waits_on_a_card_and_nothing_is_written(clean, monkeypatch):
    draft, session_id = _asking_session(monkeypatch)
    seq = loop.add_person_turn(session_id, "use HISAT2")
    script = ScriptedAgentTransport([_choose()])
    assert loop.run_turn(session_id, seq, transport=script) == "waiting"
    assert _producers(draft) == []
    [card] = [e for e in record.events(loop.conversation_of(session_id)) if e["kind"] == "card"]
    assert card["card"] == "permission"
    [held] = card["body"]["calls"]
    assert (held["name"], held["because"]) == ("choose_tool", "little memory")
    results = [e["name"] for e in record.events(loop.conversation_of(session_id))
               if e["kind"] == "tool_result"]
    assert results == ["read_goal"], "the read ran"


def test_allowing_writes_the_change_and_the_turn_goes_on(clean, monkeypatch, queued):
    draft, session_id = _asking_session(monkeypatch)
    seq = loop.add_person_turn(session_id, "use HISAT2")
    loop.run_turn(session_id, seq, transport=ScriptedAgentTransport([_choose()]))
    client = TestClient(create_app())
    allowed = client.post(f"{BASE}/{session_id}/turns/{seq}/permission", json={"allow": True})
    assert allowed.status_code == 202, allowed.text
    assert queued[-1] == ("run_agent_turn", (loop.conversation_of(session_id), seq, True))
    assert loop.run_turn(session_id, seq, transport=ScriptedAgentTransport(
        [AgentReply(text="Switched to HISAT2.")]), resume=True) == "answered"
    assert _producers(draft) == [(HISAT2, "model")], "allowed, and still the AI's choice"


def test_denying_writes_nothing_and_the_agent_reads_that(clean, monkeypatch, queued):
    draft, session_id = _asking_session(monkeypatch)
    seq = loop.add_person_turn(session_id, "use HISAT2")
    loop.run_turn(session_id, seq, transport=ScriptedAgentTransport([_choose()]))
    TestClient(create_app()).post(f"{BASE}/{session_id}/turns/{seq}/permission",
                                  json={"allow": False})
    script = ScriptedAgentTransport([AgentReply(text="Keeping STAR then.")])
    loop.run_turn(session_id, seq, transport=script, resume=False)
    assert _producers(draft) == []
    assert "declined" in script.sent[0][-1]["content"]


def test_writing_instead_declines_and_the_message_is_answered(clean, monkeypatch, queued):
    import asyncio

    draft, session_id = _asking_session(monkeypatch)
    seq = loop.add_person_turn(session_id, "use HISAT2")
    loop.run_turn(session_id, seq, transport=ScriptedAgentTransport([_choose()]))
    later, _ = asyncio.run(chat.say(session_id, "actually, keep STAR"))
    declined = [e for e in record.events(loop.conversation_of(session_id))
                if e["kind"] == "tool_result" and e["turn"] == seq and not e["ok"]]
    assert [e["name"] for e in declined] == ["choose_tool"]
    read = TestClient(create_app()).get(f"{BASE}/{session_id}").json()
    assert next(t for t in read["turns"] if t["seq"] == seq)["state"] == "answered"
    assert later == seq + 2 and _producers(draft) == []


def test_only_a_waiting_turn_takes_an_answer(clean, monkeypatch, queued):
    draft, session_id = _asking_session(monkeypatch)
    seq = loop.add_person_turn(session_id, "hello")
    loop.run_turn(session_id, seq, transport=ScriptedAgentTransport([AgentReply(text="Hi.")]))
    refused = TestClient(create_app()).post(f"{BASE}/{session_id}/turns/{seq}/permission",
                                            json={"allow": True})
    assert refused.status_code == 409 and "MI0235" in refused.text


def test_the_mode_is_set_and_read_back(clean, monkeypatch):
    _, session_id = _asking_session(monkeypatch)
    client = TestClient(create_app())
    assert client.get(f"{BASE}/{session_id}").json()["mode"] == "ask_first"
    switched = client.post(f"{BASE}/{session_id}/mode", json={"mode": "review_after"})
    assert switched.status_code == 204
    assert client.get(f"{BASE}/{session_id}").json()["mode"] == "review_after"


def test_review_after_writes_at_once(clean, monkeypatch):
    draft, session_id = _asking_session(monkeypatch)
    chat.set_mode(session_id, "review_after")
    seq = loop.add_person_turn(session_id, "use HISAT2")
    loop.run_turn(session_id, seq, transport=ScriptedAgentTransport(
        [_choose(), AgentReply(text="Switched.")]))
    assert _producers(draft) == [(HISAT2, "model")]
