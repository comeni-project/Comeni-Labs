"""Background work. Launching a head process does not belong in a request — it outlives one.

The same shape `mendel-api` takes for gates: the route writes a row and returns in single-digit
milliseconds, and the work that can take three days happens somewhere a browser is not waiting.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from arq import cron, func
from arq.connections import RedisSettings
from arq.worker import Worker
from redis.exceptions import RedisError
from wiener_core.policy import IntentKind, Policy, Reason, decide

from wiener_api import db, main, repository
from wiener_api.services import control, launcher, projection, retention, stream, verbs
from wiener_api.services.installation import lost_after_ms
from wiener_api.services.launcher import launch
from wiener_api.services.projection import beat
from wiener_api.settings import settings


async def launch_job(ctx: dict, run_id: str, params: dict | None = None) -> str:
    """The run id only. Its parameters wait in its own directory (`launcher.params_path`), never
    in a table (invariant 15) and no longer in this job, so a Redis that loses the job loses a
    delay, not the run (#273).

    `params` is accepted for a job queued before that change: they are written where the
    launcher reads them, unless the run already has its file."""
    if params and not launcher.params_path(run_id).exists():
        launcher.write_params(run_id, params)
    # In a thread (#568): `launch` is blocking work, and on the worker's event loop it held
    # every other job, the heartbeat included, until the run had started.
    await asyncio.to_thread(launch, run_id)
    return run_id


async def fetch_results_job(ctx: dict, run_id: str) -> str:
    """Bring a run's results home again, when the first copy did not arrive whole."""
    await asyncio.to_thread(launcher.fetch_results, run_id)
    return run_id


async def requeue_queued(ctx: dict) -> int:
    """Every run still `queued` is queued again when the worker starts. Safe because `launch`
    claims a run before it does anything and skips one already claimed (#273)."""
    with db.session_scope() as session:
        ids = [run.id for run in repository.queued(session, settings.lab_id)]
    for run_id in ids:
        await ctx["redis"].enqueue_job("launch_job", run_id)
    return len(ids)


async def heartbeat_job(ctx: dict) -> int:
    """Append a heartbeat to every unfinished run. **The clock lives here and nowhere else.**

    `wiener-core` may not read one (§6.1), so the passage of time reaches the fold as an event
    — and this is the thing that appends it. Without it `RunPhase.LOST` is a phase nothing can
    ever produce and `decide()`'s give-up branch is unreachable, which is what A175 left behind
    when it gave the heartbeat a type and a constructor and no author.

    A heartbeat is deliberately **not** a sign of life: `fold` leaves `last_activity_ms` alone
    for it, so a run that Nextflow has gone quiet on is distinguishable from one Wiener is
    merely still watching.
    """
    now_ms = int(datetime.now(UTC).timestamp() * 1000)
    return await asyncio.to_thread(_beat_every_run, now_ms)


def _beat_every_run(now_ms: int) -> int:
    """**One transaction per run** (#568): each beat takes its run's row lock, and in one
    transaction every run stayed locked until the last was beaten, while one failure undid
    them all. Off the event loop, as blocking database work."""
    policy = Policy(lost_after_ms=lost_after_ms())
    with db.session_scope() as session:
        ids = [run.id for run in repository.unfinished(session, settings.lab_id)]
    for run_id in ids:
        with db.session_scope() as session:
            run = repository.run(session, settings.lab_id, run_id)
            if run is None:
                continue
            state = beat(session, settings.lab_id, run.id, now_ms)
            if _given_up_on(state, policy, now_ms):
                # **An observation, not a verb.** `lost` is a fact about a run in the same way
                # `failed` is; cancelling and relaunching are verbs and they wait for W4 and an
                # approval. Nothing here touches the world — the head process, wherever it is,
                # is not signalled.
                #
                # **Recorded as an event** (audit 4, X6), so everything that replays the run
                # says lost, and not sticky: a later Nextflow event folds it back to running.
                projection.give_up(session, settings.lab_id, run.id, now_ms)
                # No event will come to let its tail go, so the verdict does (issue 274). The
                # tail is lossy and the record is not: a Redis that cannot hear this is logged.
                try:
                    stream.retire(run.id)
                except RedisError as exc:
                    logging.getLogger(__name__).warning("run %s: tail not retired: %s",
                                                        run.id, exc)
    return len(ids)


def _given_up_on(state, policy: Policy, now_ms: int) -> bool:
    return any(
        intent.kind is IntentKind.GIVE_UP and intent.because is Reason.NO_EVENTS
        for intent in decide(state, policy, now_ms)
    )


async def warn_about_the_pairing(ctx: dict) -> None:
    """**The container that holds the socket is the one that can see it.**

    `main.create_app` checks this too and, in the compose topology, always finds nothing: the
    socket is mounted on the worker and not on the API, so that warning could never fire where
    it matters. A check that cannot fire is worse than no check, because it reads as one.

    Either half is a choice. The pair — an API anyone can reach and a worker that can start
    containers on the host — is how a laboratory tool becomes a way into a laboratory's
    machine.
    """
    if main.socket_is_mounted() and not settings.api_token:
        logging.getLogger(__name__).warning(
            "This worker can start containers on the host (the Docker socket is mounted) and "
            "WIENER_API_TOKEN is unset, so the API in front of it accepts every request. "
            "ANYONE WHO CAN REACH THAT API CAN REACH THIS HOST. Set WIENER_API_TOKEN before "
            "exposing it beyond localhost — docs/design/wiener.md §12.1.",
        )


async def cancel_job(ctx: dict, run_id: str, who: str, why: str) -> tuple[str, str]:
    """A cancel sent to this worker because it holds the run's process (`control.cancel`)."""
    return await asyncio.to_thread(verbs.cancel, run_id, who=who, why=why)


async def keep_present(redis, every: float = 60) -> None:
    """Say this worker is here, every minute, from its own loop. **Not an arq cron**: arq gives a
    cron job one id per minute for every host, so with two workers only one announced (review
    of audit 5)."""
    while True:
        await control.announce(redis)
        await asyncio.sleep(every)


async def stop_containers_job(ctx: dict, run_id: str) -> int:
    """A run whose worker is gone: its steps' containers, on this host, stopped."""
    from wiener_api.services import containers

    return await asyncio.to_thread(containers.stop_for, run_id)


def control_worker(redis) -> Worker:
    """The worker for verbs on this host's runs: its own queue, so a cancel never waits behind a
    launch that is uploading for days, and one try, since a verb is asked for once."""
    return Worker(
        functions=[func(cancel_job, max_tries=1, timeout=60, keep_result=120),
                   func(stop_containers_job, max_tries=1, timeout=120, keep_result=0)],
        queue_name=control.queue_of(control.host()),
        redis_pool=redis, handle_signals=False, max_jobs=4, max_tries=1,
    )


def _control_ended(task: asyncio.Task, presence: asyncio.Task) -> None:
    """Presence means the control worker is serving: when it stops, so does saying so."""
    presence.cancel()
    if not task.cancelled() and task.exception() is not None:
        logging.getLogger(__name__).error("the control worker stopped; cancels cannot reach "
                                          "this host's runs", exc_info=task.exception())


async def on_startup(ctx: dict) -> None:
    await warn_about_the_pairing(ctx)
    await asyncio.to_thread(launcher.end_interrupted)
    await requeue_queued(ctx)
    ctx["control"] = control_worker(ctx["redis"])
    serving = asyncio.create_task(ctx["control"].async_run())
    presence = asyncio.create_task(keep_present(ctx["redis"]))
    serving.add_done_callback(lambda task: _control_ended(task, presence))
    ctx["control_tasks"] = (serving, presence)


async def on_shutdown(ctx: dict) -> None:
    if "control" in ctx:
        for task in ctx["control_tasks"]:
            task.cancel()
        await control.forget(ctx["redis"])


class WorkerSettings:
    functions = [
        # No limit of minutes: a launch uploads its run's files to where it runs (audit 2, D11).
        func(launch_job, timeout=timedelta(days=7)),
        func(fetch_results_job, timeout=timedelta(days=1)),
    ]
    on_startup = on_startup
    on_shutdown = on_shutdown
    cron_jobs = [
        # Every five minutes. The interval only has to be finer than the coarsest thing that
        # reads it, and §17's `LOST` window is deliberately blunt — it must exceed the slowest
        # single task, and a six-hour STAR align emits nothing while it runs.
        cron(heartbeat_job, minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55}),
        # Part H: once a day, what is past its retention limit.
        cron(retention.retention_sweep, hour=4, minute=0),
        # A run's working files whose limit is due, within five minutes of it ending.
        cron(retention.clear_ended_work_job, minute=set(range(0, 60, 5))),
    ]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
