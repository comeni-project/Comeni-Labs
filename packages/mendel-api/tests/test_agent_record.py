"""A conversation's record: events in order, published as they land, and a stop the loop reads."""

import json
import threading

import pytest
from comeni_ai.agent.events import Card, Ended, Said, Text, ToolCalled, ToolReturned, TurnEnd
from comeni_core.plan.draft import DraftGraph
from fakeredis import FakeRedis
from mendel_api.agent import loop
from mendel_api.services import agent_record as record
from mendel_api.services import drafts
from mendel_api_tests.blocks import blocks_of
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")


@pytest.fixture
def fake_redis(monkeypatch):
    fake = FakeRedis(decode_responses=True)
    monkeypatch.setattr(record, "redis", lambda: fake)
    return fake


@pytest.fixture
def draft_id(clean):
    return drafts.create(DraftGraph(), "record", "ana")


def _conversation(draft: str) -> str:
    return loop.conversation_of(loop.start_session(draft, who="test"))


def test_events_come_back_in_seq_order_after_a_cursor(draft_id, fake_redis):
    conversation_id = _conversation(draft_id)
    store = record.EventStore()
    for n, text in enumerate(["a", "b", "c"]):
        assert store.append(conversation_id, Text(turn=1, text=text)) == n
    assert [e["text"] for e in record.events(conversation_id)] == ["a", "b", "c"]
    assert [e["seq"] for e in record.events(conversation_id, after=0)] == [1, 2]
    first = record.events(conversation_id)[0]
    assert {k: v for k, v in first.items() if k != "at"} == {
        "seq": 0, "kind": "text", "turn": 1, "text": "a"}
    assert first["at"]


def test_appending_bumps_the_conversation_not_the_session(draft_id, fake_redis):
    from mendel_api.db import session_scope
    from mendel_api.models import AgentConversation, PipelineAuthoringSession

    session_id = loop.start_session(draft_id, who="test")
    conversation_id = loop.conversation_of(session_id)
    with session_scope() as db:
        before = (db.get(AgentConversation, conversation_id).row_version,
                  db.get(PipelineAuthoringSession, session_id).row_version)
    record.EventStore().append(conversation_id, Text(turn=1, text="a"))
    with session_scope() as db:
        after = (db.get(AgentConversation, conversation_id).row_version,
                 db.get(PipelineAuthoringSession, session_id).row_version)
    assert after == (before[0] + 1, before[1])


def test_two_appends_never_share_a_seq(draft_id, fake_redis):
    conversation_id = _conversation(draft_id)
    store = record.EventStore()
    seqs: list[int] = []

    def append(n: int) -> None:
        for i in range(5):
            seqs.append(store.append(conversation_id, Text(turn=1, text=f"{n}-{i}")))

    threads = [threading.Thread(target=append, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(seqs) == list(range(20))


def test_the_sink_publishes_each_event_with_its_seq_and_each_delta(draft_id, fake_redis):
    conversation_id = _conversation(draft_id)
    listener = fake_redis.pubsub()
    listener.subscribe(record.channel(conversation_id))
    listener.get_message(timeout=1)
    sink = record.PostgresRedisSink(conversation_id)
    sink.delta(1, "Hel")
    sink.emit(Text(turn=1, text="Hello"))
    got = [json.loads(m["data"]) for m in iter(lambda: listener.get_message(timeout=1), None)]
    assert got[0] == {"delta": "Hel", "turn": 1}
    assert {k: v for k, v in got[1].items() if k != "at"} == {
        "seq": 0, "kind": "text", "turn": 1, "text": "Hello"}


def test_a_redis_that_is_down_does_not_stop_the_record(draft_id, monkeypatch):
    conversation_id = _conversation(draft_id)

    class Down:
        def publish(self, *a):
            raise ConnectionError("redis is down")

    monkeypatch.setattr(record, "redis", lambda: Down())
    sink = record.PostgresRedisSink(conversation_id)
    sink.delta(1, "x")
    sink.emit(Text(turn=1, text="kept"))
    assert [e["text"] for e in record.events(conversation_id)] == ["kept"]


def test_a_stop_is_read_once_then_cleared_at_the_next_turn(draft_id, fake_redis):
    conversation_id = _conversation(draft_id)
    controls = record.RedisControls(conversation_id)
    assert controls.stopped() is False
    record.request_stop(conversation_id)
    assert controls.stopped() is True
    record.clear_stop(conversation_id)
    assert controls.stopped() is False


def test_typed_events_read_back_as_the_cores_events(draft_id, fake_redis):
    conversation_id = _conversation(draft_id)
    store = record.EventStore()
    written = [Said(turn=0, text="hi"), Text(turn=1, text="hello"),
               Ended(turn=1, reason=TurnEnd.ANSWERED)]
    for event in written:
        store.append(conversation_id, event)
    assert record.typed(conversation_id) == written
    assert record.typed(conversation_id, before_turn=1) == written[:1]


def test_blocks_are_projected_from_events_for_the_old_screen():
    events = [
        {"seq": 0, "kind": "text", "turn": 3, "text": "Reading."},
        {"seq": 1, "kind": "tool_call", "turn": 3, "call_id": "c1", "name": "read_step",
         "arguments": {"node": "s1"}, "note": {"label": "Read the step s1", "node": "s1",
                                                "doing": "Reading the step s1"}},
        {"seq": 2, "kind": "tool_result", "turn": 3, "call_id": "c1", "name": "read_step",
         "ok": True, "view": {}, "refusal": None, "note": {"label": "Read the step s1",
                                                            "node": "s1"}},
        {"seq": 3, "kind": "card", "turn": 3, "card": "question", "body": {
            "kind": "asked", "id": "q1", "question": "Paired?", "shape": "yes_no",
            "options": [], "unit": "", "type_id": None}},
        {"seq": 4, "kind": "turn_end", "turn": 3, "reason": "asked", "code": None, "text": ""},
    ]
    assert blocks_of(events) == [
        {"id": "say-3-0", "kind": "message", "text": "Reading.", "narration": True},
        {"id": "tool-3-1", "kind": "tool", "name": "read_step", "ok": True,
         "label": "Read the step s1", "node": "s1"},
        {"id": "ask-3", "kind": "ask", "question_id": "q1", "question": "Paired?",
         "shape": "yes_no", "options": [], "unit": "", "type_id": None},
    ]


def test_a_tool_still_running_projects_as_running():
    events = [{"seq": 0, "kind": "tool_call", "turn": 2, "call_id": "c", "name": "resolve",
               "arguments": {}, "note": {"label": "Built the pipeline",
                                         "doing": "Building the pipeline"}}]
    assert blocks_of(events) == [
        {"id": "tool-2-0", "kind": "tool", "name": "resolve", "ok": True, "running": True,
         "label": "Building the pipeline"}]


def test_a_failed_turn_projects_its_notice():
    events = [{"seq": 0, "kind": "turn_end", "turn": 4, "reason": "failed", "code": "MA0007",
               "text": "The AI did not answer. Try again."}]
    assert blocks_of(events) == [
        {"id": "failed-4", "kind": "notice", "notice": "refusal",
         "text": "The AI did not answer. Try again.", "code": "MA0007"}]


def test_unused_names_stay_importable():
    assert Card and ToolCalled and ToolReturned


def test_a_deleted_turns_numbers_are_never_handed_out_again(draft_id, fake_redis):
    """Final review, issue 1: Retry deletes the failed turn's events, the newest ones, and the next
    events took their numbers; a page and a follower already past them dropped the new ones."""
    conversation_id = _conversation(draft_id)
    store = record.EventStore()
    store.append(conversation_id, Text(turn=0, text="said"))
    failed = store.append(conversation_id, Text(turn=1, text="failed"))
    record.delete_turn(conversation_id, 1)
    assert store.append(conversation_id, Text(turn=1, text="again")) == failed + 1
