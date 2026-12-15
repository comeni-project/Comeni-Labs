"""Following a conversation: recorded events after a cursor, then live ones and text pieces."""

import asyncio
import json

import pytest
from comeni_ai.agent.events import Text
from comeni_core.plan.draft import DraftGraph
from fakeredis import FakeAsyncRedis, FakeServer
from fastapi.testclient import TestClient
from mendel_api.agent import follow, loop
from mendel_api.main import create_app
from mendel_api.services import agent_record as record
from mendel_api.services import drafts
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")


def _session() -> str:
    return loop.start_session(drafts.create(DraftGraph(), "stream", "ana"), who="ana")


def _parse(chunks: list[str]) -> list[tuple[str, dict]]:
    out = []
    for chunk in chunks:
        if chunk.startswith(":"):
            continue
        kind = "message"
        data = None
        for line in chunk.strip().splitlines():
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        out.append((kind, data))
    return out


async def _take(generator, n: int) -> list[str]:
    got = []
    async for chunk in generator:
        got.append(chunk)
        if len(got) == n:
            break
    await generator.aclose()
    return got


def test_the_stream_sends_recorded_events_after_the_cursor(clean):
    session_id = loop.conversation_of(_session())
    sink = record.PostgresRedisSink(session_id)
    for text in ("a", "b", "c"):
        sink.emit(Text(turn=1, text=text))
    redis = FakeAsyncRedis(decode_responses=True)
    chunks = asyncio.run(_take(follow.following(session_id, 0, redis, follow=False), 99))
    parsed = _parse(chunks)
    assert [d["text"] for k, d in parsed if k == "message"] == ["b", "c"]
    assert parsed[-1][0] == "idle"
    assert "id: 1\n" in chunks[0]


def test_live_events_and_deltas_follow_and_nothing_is_sent_twice(clean):
    session_id = loop.conversation_of(_session())
    server = FakeServer()
    redis = FakeAsyncRedis(server=server, decode_responses=True)
    sync = __import__("fakeredis").FakeRedis(server=server, decode_responses=True)
    record.redis = lambda: sync  # the autouse fixture restores the seam after the test
    sink = record.PostgresRedisSink(session_id)
    sink.emit(Text(turn=1, text="recorded"))

    async def run():
        generator = follow.following(session_id, -1, redis, keepalive=0.2)
        first = await generator.__anext__()  # the recorded event, after subscribing
        sink.delta(2, "Hel")
        sink.emit(Text(turn=2, text="Hello"))
        sync.publish(record.channel(session_id), json.dumps(
            {"seq": 0, "kind": "text", "turn": 1, "text": "recorded"}))  # already sent
        rest = []
        async for chunk in generator:
            if not chunk.startswith(":"):
                rest.append(chunk)
            if len(rest) == 3:
                break
        await generator.aclose()
        return [first, *rest]

    parsed = _parse(asyncio.run(run()))
    kinds = [(k, d.get("text") or d.get("delta")) for k, d in parsed]
    assert kinds[0] == ("message", "recorded")
    assert ("delta", "Hel") in kinds and ("message", "Hello") in kinds
    assert [k for k in kinds if k == ("message", "recorded")] == [("message", "recorded")]


def test_stop_sets_the_flag_the_loop_reads(clean):
    session_id = _session()
    client = TestClient(create_app())
    answered = client.post(f"/api/pipeline/authoring/{session_id}/stop")
    assert answered.status_code == 202, answered.text
    assert record.RedisControls(loop.conversation_of(session_id)).stopped() is True


def test_the_stream_route_answers_with_server_sent_events(clean):
    session_id = _session()
    record.PostgresRedisSink(loop.conversation_of(session_id)).emit(Text(turn=1, text="hi"))
    client = TestClient(create_app())
    with client.stream("GET", f"/api/pipeline/authoring/{session_id}/events/stream",
                       params={"after": -1, "follow": False}) as answered:
        assert answered.status_code == 200
        assert answered.headers["content-type"].startswith("text/event-stream")
        body = "".join(answered.iter_text())
    assert '"text": "hi"' in body or '"text":"hi"' in body
    assert "event: idle" in body
