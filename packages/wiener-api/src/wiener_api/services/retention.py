"""Wiener's daily sweep (Part H spec §5.2): a run's working files by outcome and age, and whole
runs once a limit is set. Results and records stay unless the run itself goes. Limits are read
from Wiener's settings on every pass, so a change on the menu reaches the next one.
"""

import shutil
from datetime import UTC, datetime, timedelta

from comeni_core.settings import catalogue
from comeni_core.settings.retention import days
from pydantic import BaseModel, ConfigDict
from wiener_core.state import ENDED, RunPhase

from wiener_api import db, repository, runners
from wiener_api.services import deletion, launcher
from wiener_api.services.installation import installation
from wiener_api.settings import settings

SUCCEEDED = {RunPhase.SUCCEEDED.value}
STOPPED = {p.value for p in ENDED - {RunPhase.SUCCEEDED}}


class LastSweep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    ran_at: datetime
    removed: dict[str, int]


def _limit(setting) -> int | None:
    return days(str(installation().get(setting)))


def _clear_work(now: datetime, phases: set[str], limit: int | None) -> int:
    if limit is None:
        return 0
    with db.session_scope() as session:
        runs = repository.finished_before(session, settings.lab_id, phases,
                                          now - timedelta(days=limit), uncleared=True)
        for run in runs:
            shutil.rmtree(launcher.work_dir(run.id) / "work", ignore_errors=True)
            run.work_cleared_at = now
        refs = [launcher.RunRef(r.id, r.runner) for r in runs]
        cleared = len(runs)
    # After the commit: a storage call never holds the sweep's transaction (#618). The runners
    # are built once for the sweep, not once a run.
    built = runners.of_installation() if refs else None
    for ref in refs:
        launcher.clean(ref, built)
    return cleared


def sweep(now: datetime) -> dict[str, int]:
    removed = {
        "work_succeeded": _clear_work(now, SUCCEEDED,
                                      _limit(catalogue.WORK_SUCCEEDED)),
        "work_failed": _clear_work(now, STOPPED, _limit(catalogue.WORK_FAILED)),
        "runs": 0,
    }
    if (limit := _limit(catalogue.RUNS)) is not None:
        with db.session_scope() as session:
            ids = [r.id for r in repository.finished_before(
                session, settings.lab_id, SUCCEEDED | STOPPED, now - timedelta(days=limit))]
        for run_id in ids:
            deletion.delete_run(run_id)
            removed["runs"] += 1
    with db.session_scope() as session:
        repository.record_sweep(session, settings.lab_id, now, removed)
    return removed


def clear_ended_work(now: datetime) -> dict[str, int]:
    """The working files whose limit is due, every five minutes (review finding 1): *When the
    run ends* means minutes after, not the next daily pass. Only a pass that removed something
    is recorded; the daily `sweep` records its zeros."""
    removed = {
        "work_succeeded": _clear_work(now, SUCCEEDED, _limit(catalogue.WORK_SUCCEEDED)),
        "work_failed": _clear_work(now, STOPPED, _limit(catalogue.WORK_FAILED)),
    }
    done = {category: count for category, count in removed.items() if count}
    if done:
        with db.session_scope() as session:
            repository.record_sweep(session, settings.lab_id, now, done)
    return removed


async def clear_ended_work_job(ctx: dict) -> dict[str, int]:
    """The five-minute entry point. The clock is read here, never inside the function."""
    return clear_ended_work(datetime.now(UTC))


def last() -> LastSweep | None:
    with db.session_scope() as session:
        found = repository.last_sweep(session, settings.lab_id)
    return None if found is None else LastSweep(ran_at=found[0], removed=found[1])


async def retention_sweep(ctx: dict) -> dict[str, int]:
    """The cron entry point. The clock is read here, never inside `sweep`."""
    return sweep(datetime.now(UTC))
