"""Background work that is not a model call. Nothing long-running may sit in a request.

A gate (the stub and test runs of a kept draft) takes up to 900s cold, and the retention sweep
walks every stored row, so both run here under ARQ.
"""

import asyncio
import logging

from arq import cron
from arq.connections import RedisSettings
from arq.worker import func

from mendel_api import agent_hook, jobs
from mendel_api.services import (
    catalogue,
    forge_releases,
    registry_releases,
    retention,
)
from mendel_api.services import gates as gate_service
from mendel_api.services.forge import publishing as forge_publish
from mendel_api.services.forge import testing as forge_tests
from mendel_api.settings import settings

log = logging.getLogger(__name__)


async def run_gate_job(ctx: dict, run_id: str) -> str:
    """Gate a kept draft. **Not a pipeline run**: a gate checks a draft; Wiener runs pipelines."""
    await gate_service.execute(run_id)
    return run_id


async def scan_analysis_data(ctx: dict, draft_id: str, who: str, revision: int) -> str:
    """Scan an analysis's ticked folders (#511): read where the files are, in a thread so the
    worker keeps answering. A scan records its own failure; it never raises."""
    from mendel_api.services.data import scan

    await asyncio.to_thread(scan.scan, draft_id, who=who, revision=revision)
    if scan.finished(draft_id, revision):
        # The data changed, so the facts did: the pipeline is built again from them, then the
        # agent hears what was found if it asked.
        try:
            await asyncio.to_thread(agent_hook.agent().rebuild_for_data, draft_id, who)
        except Exception:  # noqa: BLE001 — the agent still hears what was found
            logging.getLogger(__name__).exception("rebuild after scanning %s failed", draft_id)
        await agent_hook.agent().data_scanned(draft_id)
    return draft_id


async def download_standard_reference(ctx: dict, set_id: str) -> str:
    """Download and verify a standard reference set (#514), in a thread. Re-checks the switch:
    one turned off after queueing stops it. A failure is written beside the set and shown."""
    from comeni_core.settings import catalogue

    from mendel_api.services import registry
    from mendel_api.services.data import standard
    from mendel_api.services.installation import installation
    from mendel_api.settings import settings

    if not installation().get(catalogue.REFERENCE_DOWNLOADS) or settings.reference_root is None:
        return "switched off"
    found = next((s for s in registry.stack().vocabulary.standards if s.set == set_id), None)
    if found is None:
        return "unknown"
    try:
        await asyncio.to_thread(standard.download, settings.reference_root, found)
    except standard.Failed as failed:
        logging.getLogger(__name__).warning("standard reference %s: %s", set_id, failed)
        return "failed"
    return "ready"


async def download_example_data(ctx: dict) -> str:
    """Download and verify the example's test data (onboarding, Run the example), in a thread.
    Pressing *Download and run* is the request: it does not wait on the references switch."""
    from mendel_api.services import onboarding
    from mendel_api.services.data import standard

    try:
        await asyncio.to_thread(onboarding.download_example_data)
    except standard.Failed as failed:
        logging.getLogger(__name__).warning("example data: %s", failed)
        return "failed"
    return "ready"


async def sweep_lost_gates(ctx: dict) -> int:
    """Fail every gate whose worker never finished it (issue 278). Returns how many.

    **On a timer, unlike the AI worker's reclaim**, which runs only at startup because a model
    call has no known length. A gate does: Nextflow is stopped at its limit, so a row live long
    past it is lost, not slow. A queue that lost the job would otherwise wait for a restart.
    """
    swept = gate_service.sweep()
    if swept:
        log.warning("failed %d gate(s) that never came back: %s", len(swept), swept)
    return len(swept)


async def sync_catalogue_job(ctx: dict) -> int:
    """Sync the forge's catalogue from nf-core (forge part 1), then pegi3s (#65). Returns the
    nf-core sync's id, or 0.

    A clone and a parse of ~2,100 folders are blocking work, so they run in a thread: the worker
    keeps serving gates meanwhile."""
    done = await asyncio.to_thread(catalogue.run_sync)
    # pegi3s beside it: its own sync and row, so one source failing leaves the other's catalogue.
    from mendel_forge.pegi3s import Pegi3sSource

    await asyncio.to_thread(catalogue.run_sync, Pegi3sSource())
    if settings.forge:  # what upstream changed for the forge's modules, now the catalogue is new
        await jobs.enqueue("check_forge_updates",
                           job_id=f"check_forge_updates:after:{done and done.id}")
    return done.id if done else 0  # 0: another sync held the source, and this one did nothing


async def run_forge_tests(ctx: dict, proposal_id: str) -> None:
    """Submit a proposal's assembled tests to Wiener; a bundle and a call each, off the loop."""
    await asyncio.to_thread(forge_tests.submit_all, proposal_id)


async def poll_forge_tests(ctx: dict) -> int:
    """Read the open forge test runs. **A cron, not a job that sleeps**: a restart loses nothing,
    and an idle stack does no work."""
    return await asyncio.to_thread(forge_tests.poll)


async def publish_forge_tool(ctx: dict, proposal_id: str, confirmed_by: str | None = None) -> None:
    """Open a proposal's pull request: a checkout, the registry's checks and a push.
    `confirmed_by`: who confirmed none of their own data is in it, when that was asked."""
    await asyncio.to_thread(forge_publish.publish, proposal_id, confirmed_by)


async def merge_forge_tool(ctx: dict, proposal_id: str, by: str) -> None:
    await asyncio.to_thread(forge_publish.merge, proposal_id, by)


async def poll_forge_pull_requests(ctx: dict) -> int:
    """Read the open pull requests, for CI and for what happens on GitHub by hand."""
    return await asyncio.to_thread(forge_publish.poll)


async def check_forge_updates(ctx: dict) -> int:
    """The forge's update check, while it is switched on: what upstream changed, as proposals."""
    from mendel_api.services.forge import updates

    return len(await updates.check())


async def cut_forge_release(ctx: dict, version: str) -> None:
    await asyncio.to_thread(forge_releases.cut, version)


async def follow_registry_releases(ctx: dict) -> str:
    """Fetch what the installation wants, and switch to it if it loads."""
    return await asyncio.to_thread(registry_releases.follow) or ""


async def startup(ctx: dict) -> None:
    """Scans a lost worker left 'scanning' say they were interrupted (a queued one still runs,
    and writes over this when it finishes). The registry is loaded now, not by the first
    job (#545). **Not without the agent** (#660): a scan's rebuild reaches it through
    `agent_hook`, inside a broad `except`; `mendel_agent.worker` composes it in."""
    from mendel_api.main import _warm
    from mendel_api.services.data import scan

    agent_hook.require()
    swept = await asyncio.to_thread(scan.sweep_interrupted)
    if swept:
        logging.getLogger(__name__).warning("%d interrupted scans marked failed", swept)
    await asyncio.to_thread(_warm)
    await refresh_registry(ctx)


async def refresh_registry(ctx: dict) -> None:
    """**A launch brings the Registry up to date**, as opening the Registry page does: a newer
    registry release, and a catalogue a day old (`catalogue.refresh`). No clock does it: Comeni
    is a tool that is often closed, so a 3 am or hourly job would fire only while it runs."""
    try:
        await catalogue.refresh()
    except Exception:  # the queue not there yet: the Registry page asks again when it opens
        logging.getLogger(__name__).warning("the registry refresh could not be queued",
                                            exc_info=True)


class WorkerSettings:
    on_startup = startup
    functions = [
        # **Its own limit, and one try** (issue 278). arq's default (300s) cancelled the stub
        # and test gates. A retry would re-run an hour-long gate unasked, into the directory the
        # first one was writing.
        func(run_gate_job, timeout=gate_service.JOB_TIMEOUT, max_tries=1),
        sweep_lost_gates,
        # One try and no kept result: ticking again queues the next revision's scan.
        func(scan_analysis_data, timeout=3600, max_tries=1, keep_result=0),
        # One try and no kept result: a failure is written beside the set; Retry queues again.
        func(download_standard_reference, timeout=4 * 3600, max_tries=1, keep_result=0),
        func(download_example_data, timeout=3600, max_tries=1, keep_result=0),
        # One try: a failed sync is recorded and shown, and waits for tomorrow or *Sync now*.
        func(sync_catalogue_job, timeout=1800, max_tries=1),
        # No kept result: it would hold the job id and refuse the next attempt.
        func(run_forge_tests, timeout=600, max_tries=1, keep_result=0),
        poll_forge_tests,
        func(publish_forge_tool, timeout=900, max_tries=1, keep_result=0),
        func(merge_forge_tool, timeout=120, max_tries=1, keep_result=0),
        poll_forge_pull_requests,
        func(check_forge_updates, timeout=900, max_tries=1, keep_result=0),
        func(cut_forge_release, timeout=120, max_tries=1, keep_result=0),
        func(follow_registry_releases, timeout=900, max_tries=1),
    ]
    """**Everything that is not a model call.** The split from `AIWorkerSettings` is about
    starvation: a model call is measured in minutes and must not hold up a gate.
    `test_the_two_worker_function_lists_are_disjoint` holds them apart, because a job on both
    lists would land on whichever queue the caller happened to pick."""
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    cron_jobs = [
        cron(sweep_lost_gates, minute={0, 15, 30, 45}, run_at_startup=True),
        # Part H: once a day, what is past its retention limit.
        cron(retention.retention_sweep, hour=4, minute=0),
        *([
            # Forge MVP 4: tests running in Wiener.
            cron(poll_forge_tests, second={0, 30}),
            # Forge MVP 5: CI on an open pull request, every minute.
            cron(poll_forge_pull_requests, second=0),
        ] if settings.forge else []),
    ]
    """**`unique=True` is arq's default and is load-bearing**: two worker replicas would
    otherwise each start the same sweep at the same minute."""
