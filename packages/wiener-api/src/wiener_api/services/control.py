"""Asking one worker to act on a run it owns (audit 5, item 1).

A run's head process lives in the container of the worker that launched it, in that container's
process namespace. Nothing else can signal it: not the API, which is another container, and not a
second worker. So each worker listens on a queue of its own, named after its host, and says it is
present with a key that expires. A verb for a started run is sent to the queue of the host that
`run.pid_host` names.

The same queue carries any later verb that must run beside a process: the vocabulary is still
`verbs`, and this module only decides where a verb runs.
"""

import asyncio
import contextlib
import os

from wiener_api import jobs
from wiener_api.services import verbs

PRESENT_FOR_SECONDS = 180
"""How long a worker counts as present after it last said so. It says so every minute."""

ANSWER_WITHIN_SECONDS = 30.0


def queue_of(host: str) -> str:
    return f"wiener:control:{host}"


def _presence_key(host: str) -> str:
    return f"wiener:worker:{host}"


def host() -> str:
    return os.uname().nodename


async def announce(redis) -> None:
    """This worker is here. Called when it starts and every minute after."""
    await redis.set(_presence_key(host()), "1", ex=PRESENT_FOR_SECONDS)


async def forget(redis) -> None:
    """This worker is stopping: a cancel for its runs is refused at once, not after a wait."""
    with contextlib.suppress(Exception):  # stopping goes on; presence expires by itself
        await redis.delete(_presence_key(host()))


async def present_hosts() -> set[str] | None:
    """Every worker that is here, by host, or `None` when Redis cannot say."""
    try:
        keys = await (await jobs.pool()).keys(_presence_key("*"))
    except Exception:  # noqa: BLE001 — "cannot say" is an answer the caller acts on
        return None
    names = (k.decode() if isinstance(k, bytes) else k for k in keys)
    return {name.removeprefix(_presence_key("")) for name in names}


async def someone_present() -> str | None:
    """A worker that is here, any of them, or `None`: every worker on this host holds its
    Docker socket, so any can stop a run's containers."""
    try:
        keys = await (await jobs.pool()).keys(_presence_key("*"))
    except Exception:  # noqa: BLE001 — nobody to ask is an answer
        return None
    hosts = sorted(k.decode() if isinstance(k, bytes) else k for k in keys)
    return hosts[0].removeprefix(_presence_key("")) if hosts else None


async def present(at: str) -> bool | None:
    """Whether the worker on this host is present. `None` when Redis cannot say."""
    try:
        return bool(await (await jobs.pool()).exists(_presence_key(at)))
    except Exception:  # noqa: BLE001 — "cannot say" is an answer the caller acts on
        return None


async def cancel(run_id: str, *, who: str, why: str) -> tuple[str, str]:
    """Cancel a run where its process is. A run with no process yet, or one this host started,
    is cancelled here; a started run goes to its worker; a run whose worker is gone is recorded
    cancelled with no signal, since its process went with that worker's container."""
    owner = await asyncio.to_thread(verbs.owner, run_id)
    if owner is None or owner == host():
        return await asyncio.to_thread(verbs.cancel, run_id, who=who, why=why)
    here = await present(owner)
    if here is None:
        raise verbs.Refused(
            f"cannot reach the worker that started this run ({owner}) to know whether it is "
            f"still there; try again in a minute")
    if not here:
        cancelled = await asyncio.to_thread(verbs.cancel, run_id, who=who, why=why, gone=True)
        # Its head died with that worker; its steps' containers did not.
        if (other := await someone_present()) is not None:
            await jobs.enqueue("stop_containers_job", run_id, queue=queue_of(other))
        return cancelled
    try:
        outcome, message = await jobs.ask("cancel_job", run_id, who, why, queue=queue_of(owner),
                                          timeout=ANSWER_WITHIN_SECONDS)
    except TimeoutError:
        # It stopped after it last said it was here: its presence lasts up to three minutes.
        raise verbs.Refused(
            f"the worker that started this run ({owner}) did not answer within "
            f"{ANSWER_WITHIN_SECONDS:.0f} s; it may have just stopped. Try again in a few "
            f"minutes") from None
    return outcome, message
