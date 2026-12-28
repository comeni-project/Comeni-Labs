"""Handing work to the worker.

One seam, for the reason `mendel_api.jobs` records: a route that reached Redis directly would
make every route test need one.
"""

import asyncio

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from wiener_api.settings import settings

_pool: ArqRedis | None = None
_lock = asyncio.Lock()


async def pool() -> ArqRedis:
    """The one connection pool, created on first use and kept."""
    global _pool
    if _pool is None:
        async with _lock:
            if _pool is None:
                _pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    return _pool


async def enqueue(name: str, *args: object, queue: str | None = None) -> None:
    """Queue a job by its worker function name, on the default queue or `queue`."""
    if queue is None:
        await (await pool()).enqueue_job(name, *args)
    else:
        await (await pool()).enqueue_job(name, *args, _queue_name=queue)


async def ask(name: str, *args: object, queue: str, timeout: float) -> object:
    """Queue a job on one queue and wait for its answer. An exception the job raised is raised
    here, so a refusal in the worker reaches the route as itself. A job not started within
    `timeout` expires rather than running later, when nobody is waiting for it."""
    job = await (await pool()).enqueue_job(name, *args, _queue_name=queue, _expires=timeout)
    if job is None:
        raise RuntimeError(f"{name} was not queued on {queue}")
    return await job.result(timeout=timeout)
