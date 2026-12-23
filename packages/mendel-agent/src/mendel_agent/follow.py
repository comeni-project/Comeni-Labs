"""Following a conversation as server-sent events: catch up from the record, then go live.

**Subscribe first, then catch up**, so nothing published between the two is missed; anything
seen in both is sent once, by `seq`. Text pieces (`event: delta`) are live only: a page that
reconnects gets the finished `text` from the record instead. `event: idle` says no turn is being
answered, so the page can stop showing it is working; the stream stays open, with a comment line
every `keepalive` seconds so proxies keep it.
"""

import asyncio
import json
from collections.abc import AsyncIterator

from mendel_api.services import agent_record as record
from mendel_api.settings import settings

from mendel_agent import conversation as service


def async_redis():
    """The seam tests replace."""
    from redis.asyncio import Redis

    return Redis.from_url(settings.redis_url, decode_responses=True)


def _event(flat: dict, shown) -> str:
    return f"id: {flat['seq']}\ndata: {json.dumps(shown(flat))}\n\n"


def _working(conversation_id: str) -> bool:
    return service.working(service.turn_states(conversation_id))


async def following(conversation_id: str, after: int, redis=None, *, follow: bool = True,
                    keepalive: float = 15.0, shown=lambda event: event) -> AsyncIterator[str]:
    """`shown` is how the agent's page reads each event: its toolset adds what each tool call is
    (`Toolset.shown`)."""
    seen = after
    listener = None
    if follow:
        listener = (redis or async_redis()).pubsub()
        await listener.subscribe(record.channel(conversation_id))
    try:
        for flat in await asyncio.to_thread(record.events, conversation_id, seen):
            seen = flat["seq"]
            yield _event(flat, shown)
        busy = await asyncio.to_thread(_working, conversation_id)
        if not busy:
            yield "event: idle\ndata: {}\n\n"
        if listener is None:
            return
        while True:
            message = await listener.get_message(ignore_subscribe_messages=True,
                                                 timeout=keepalive)
            if message is None:
                now = await asyncio.to_thread(_working, conversation_id)
                if busy and not now:
                    yield "event: idle\ndata: {}\n\n"
                busy = now
                yield ": still here\n\n"
                continue
            data = json.loads(message["data"])
            if "delta" in data:
                busy = True
                yield f"event: delta\ndata: {json.dumps(data)}\n\n"
            elif data.get("seq", -1) > seen:
                seen = data["seq"]
                busy = data.get("kind") != "turn_end"
                yield _event(data, shown)
                if not busy:
                    yield "event: idle\ndata: {}\n\n"
    finally:
        if listener is not None:
            await listener.unsubscribe(record.channel(conversation_id))
            await listener.aclose()
