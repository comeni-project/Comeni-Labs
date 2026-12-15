"""The agent chat's API (#463): start, say, answer, retry, review; the scripted routes are gone."""

import pytest
from comeni_ai.agent import AgentReply, ScriptedAgentTransport, ToolCall
from comeni_ai.agent.events import Text
from fastapi.testclient import TestClient
from mendel_api import jobs
from mendel_api.agent import conversation, loop
from mendel_api.main import create_app
from mendel_api.services import agent_record as record
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

BASE = "/api/pipeline/authoring"
HISAT2 = "nf-core/hisat2/align@2.2.2"


@pytest.fixture
def queued(monkeypatch):
    seen: list[tuple] = []

    async def enqueue(name, *args, job_id=None, queue=jobs.DEFAULT_QUEUE, expires=None):
        seen.append((name, args, job_id, queue))
        return True

    monkeypatch.setattr(jobs, "enqueue", enqueue)
    return seen


async def _queued() -> bool:
    return True


def _answer(monkeypatch, replies, session_id, seq):
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    loop.run_turn(session_id, seq, transport=ScriptedAgentTransport(replies))


def test_starting_writes_the_persons_turn_and_queues_the_agent(clean, queued):
    started = TestClient(create_app()).post(BASE, json={"prompt": "gene counts from RNA-seq"})
    assert started.status_code == 201, started.text
    body = started.json()
    session = body["session"]
    assert [(t["role"], t["state"]) for t in session["turns"]] == [
        ("person", "answered"), ("assistant", "pending")]
    assert session["working"] is True
    [(name, args, job_id, queue)] = queued
    conversation_id = loop.conversation_of(session["id"])
    assert name == "run_agent_turn" and args == (conversation_id, 1) and queue == jobs.AI_QUEUE
    assert job_id == f"agent:{conversation_id}:1"


def test_answering_a_question_queues_the_next_turn(clean, queued, monkeypatch):
    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    _answer(monkeypatch, [AgentReply(calls=[ToolCall(id="c", name="ask", arguments={
        "question": "Paired?", "shape": "yes_no"})])], session["id"], 1)
    read = client.get(f"{BASE}/{session['id']}").json()
    [asked] = [e["body"] for e in read["events"] if e["kind"] == "card" and e["card"] == "question"]
    answered = client.post(f"{BASE}/{session['id']}/questions/{asked['id']}",
                           json={"value": "yes"})
    assert answered.status_code == 202, answered.text
    assert queued[-1][1] == (loop.conversation_of(session["id"]), 3)
    turns = client.get(f"{BASE}/{session['id']}").json()["turns"]
    assert turns[2]["role"] == "person" and "yes" in turns[2]["text"].lower()


def test_retry_requeues_only_a_failed_turn(clean, queued, monkeypatch):
    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    _answer(monkeypatch, [_reply("Done")], session["id"], 1)
    assert client.post(f"{BASE}/{session['id']}/turns/1/retry").status_code == 409

    class Down:
        def converse(self, access, messages, tools, *, tool_choice=None, cache_key=None,
                     on_delta=None):
            raise TimeoutError("MA0003: no answer")

    seq = client.post(f"{BASE}/{session['id']}/messages", json={"text": "again"}).json()["seq"]
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    loop.run_turn(session["id"], seq, transport=Down())
    retried = client.post(f"{BASE}/{session['id']}/turns/{seq}/retry")
    assert retried.status_code == 202, retried.text
    assert queued[-1][1] == (loop.conversation_of(session["id"]), seq)
    turn = next(t for t in client.get(f"{BASE}/{session['id']}").json()["turns"]
                if t["seq"] == seq)
    assert turn["state"] == "pending"


def test_reviewing_clears_the_ai_marks(clean, queued, monkeypatch):
    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    from mendel_api.services import decisions
    from mendel_resolver.goal import Goal
    from support.example import example_mapping

    decisions.import_goal(session["draft_id"], Goal.model_validate(example_mapping()), who="ana")
    _answer(monkeypatch, [
        AgentReply(calls=[ToolCall(id="r", name="read_goal", arguments={})]),
        AgentReply(calls=[ToolCall(id="c", name="choose_tool", arguments={
            "type_id": "alignment.bam", "contract": HISAT2, "because": "less memory"})]),
        AgentReply(calls=[ToolCall(id="b", name="resolve", arguments={})]),
        _reply("Built with HISAT2."),
    ], session["id"], 1)
    marked = client.get(f"{BASE}/{session['id']}").json()["ai_unreviewed"]
    assert any(m["node"] == "hisat2_align" for m in marked), marked
    # The card says why, in the AI's words (walk 2026-11-15).
    [hisat] = [m for m in marked if m["node"] == "hisat2_align"]
    assert "less memory" in hisat["because"], hisat
    assert client.post(f"{BASE}/{session['id']}/reviewed", json={"nodes": "all"}).status_code == 200
    assert client.get(f"{BASE}/{session['id']}").json()["ai_unreviewed"] == []


def test_a_turn_that_cannot_be_queued_fails_and_can_be_retried(clean, queued, monkeypatch):
    """#463 review: with the queue down, the agent's turn must not wait for a job that never
    comes; it fails at once, coded, and Retry is offered."""
    async def down(*args, **kwargs):
        raise ConnectionError("redis is down")

    monkeypatch.setattr(jobs, "enqueue", down)
    client = TestClient(create_app())
    started = client.post(BASE, json={"prompt": "counts"})
    assert started.status_code == 201, started.text
    session = started.json()["session"]
    read = client.get(f"{BASE}/{session['id']}").json()
    last = read["turns"][-1]
    assert last["state"] == "failed" and read["working"] is False
    assert [e["code"] for e in read["events"]
            if e["kind"] == "turn_end" and e["turn"] == last["seq"]] == ["MI0220"]
    monkeypatch.setattr(jobs, "enqueue", lambda *a, **k: _queued())
    retried = client.post(f"{BASE}/{session['id']}/turns/{last['seq']}/retry")
    assert retried.status_code == 202, retried.text


def test_a_turn_whose_worker_died_is_failed_when_the_page_reads_it(clean, queued, monkeypatch):
    """#463 review: a worker killed mid-turn writes nothing, so the turn would stay pending and
    the page would poll for good. Read after a grace period with no job queued or running, it
    is failed, coded, and Retry is offered."""
    from datetime import timedelta

    from mendel_api.db import session_scope
    from mendel_api.models import AgentTurn
    from sqlalchemy import select

    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]

    async def gone(job_id, queue=jobs.DEFAULT_QUEUE):
        return False

    monkeypatch.setattr(jobs, "running", gone)
    assert client.get(f"{BASE}/{session['id']}").json()["working"] is True, \
        "a turn just started is given time for its job to begin"
    with session_scope() as db:
        turn = db.scalar(select(AgentTurn).where(
            AgentTurn.conversation_id == loop.conversation_of(session["id"]), AgentTurn.seq == 1))
        turn.at = turn.at - timedelta(minutes=5)
    read = client.get(f"{BASE}/{session['id']}").json()
    assert read["working"] is False and read["turns"][-1]["state"] == "failed"
    assert [e["code"] for e in read["events"]
            if e["kind"] == "turn_end" and e["turn"] == read["turns"][-1]["seq"]] == ["MI0220"]


def test_the_scripted_flow_routes_are_gone(clean, queued):
    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    for path in (f"/{session['id']}/proposals/p/decide", f"/{session['id']}/retry",
                 f"/{session['id']}/suggestions/s", f"/{session['id']}/disagreements/p"):
        assert client.post(BASE + path, json={}).status_code in (404, 405), path


def _reply(message):
    return AgentReply(text=message)


def test_mentions_reach_the_record_and_the_model(clean, queued, monkeypatch):
    """Step 2, slice 2: what the person pointed at with @ travels as ids, beside their words."""
    from mendel_api.services import agent_record as record

    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    pointed = ["star_align", "star_align.threads"]
    said = client.post(f"{BASE}/{session['id']}/messages",
                       json={"text": "why this one?", "mentions": pointed})
    assert said.status_code == 202, said.text
    [event] = [e for e in record.events(loop.conversation_of(session["id"]))
               if e["kind"] == "said" and e["text"] == "why this one?"]
    assert event["mentions"] == ["star_align", "star_align.threads"]
    sent = loop.conversation(session["id"], said.json()["seq"] + 1)
    assert "(Pointed at: star_align, star_align.threads)" in sent.turns[-1].content


def test_a_mention_that_is_not_an_id_is_refused(clean, queued):
    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    refused = client.post(f"{BASE}/{session['id']}/messages",
                          json={"text": "x", "mentions": ["/home/ana/reads.fq"]})
    assert refused.status_code == 422


def _waiting(client) -> tuple[str, int]:
    """A session whose first turn is answered and whose second message waits for its answer."""
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    said = client.post(f"{BASE}/{session['id']}/messages", json={"text": "and trim first"})
    seq = said.json()["seq"]
    return session["id"], seq


def test_withdraw_removes_a_waiting_message_and_its_answer(clean, queued):
    from mendel_api.services import agent_record as record

    client = TestClient(create_app())
    session_id, seq = _waiting(client)
    gone = client.delete(f"{BASE}/{session_id}/turns/{seq - 1}")
    assert gone.status_code == 204, gone.text
    read = client.get(f"{BASE}/{session_id}").json()
    assert [t["seq"] for t in read["turns"]] == [0, 1]
    assert not [e for e in record.events(loop.conversation_of(session_id))
                if e["turn"] in (seq - 1, seq)]


def test_a_withdrawn_turns_job_calls_no_model(clean, queued, monkeypatch):
    client = TestClient(create_app())
    session_id, seq = _waiting(client)
    assert client.delete(f"{BASE}/{session_id}/turns/{seq - 1}").status_code == 204
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    script = ScriptedAgentTransport([])
    assert loop.run_turn(session_id, seq, transport=script) == "withdrawn"
    assert script.sent == []


def test_withdraw_is_refused_once_the_answer_started(clean, queued):
    import sqlalchemy as sa
    from mendel_api.db import engine

    client = TestClient(create_app())
    session_id, seq = _waiting(client)
    with engine.connect() as answering:  # the answer's turn, begun
        answering.execute(sa.text("SELECT pg_advisory_lock(:k)"),
                          {"k": loop.answer_key(session_id, seq)})
        refused = client.delete(f"{BASE}/{session_id}/turns/{seq - 1}")
        answering.execute(sa.text("SELECT pg_advisory_unlock(:k)"),
                          {"k": loop.answer_key(session_id, seq)})
    assert refused.status_code == 409 and "MI0232" in refused.text


def test_only_a_persons_waiting_message_is_withdrawn(clean, queued):
    client = TestClient(create_app())
    session_id, seq = _waiting(client)
    assert client.delete(f"{BASE}/{session_id}/turns/{seq}").status_code == 409, \
        "an answer is not a message the person sent"
    assert client.delete(f"{BASE}/{session_id}/turns/99").status_code == 404


def test_the_session_view_reports_the_conversations_mode_and_version(clean, monkeypatch, queued):
    """The mode and the version that moves with each event are the conversation's (forge plan,
    slice 0); the session's own `row_version` stays the blueprint's."""
    client = TestClient(create_app())
    session = client.post(BASE, json={"prompt": "counts"}).json()["session"]
    before = client.get(f"{BASE}/{session['id']}").json()
    assert before["mode"] == "review_after"
    assert client.post(f"{BASE}/{session['id']}/mode", json={"mode": "ask_first"}).is_success
    record.PostgresRedisSink(loop.conversation_of(session["id"])).emit(Text(turn=1, text="hi"))
    after = client.get(f"{BASE}/{session['id']}").json()
    assert after["mode"] == "ask_first"
    assert after["conversation_version"] == before["conversation_version"] + 2
    assert after["row_version"] == before["row_version"]
