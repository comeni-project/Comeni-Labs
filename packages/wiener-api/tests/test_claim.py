"""The run queue in Postgres: a worker claims the next run from the run table (spec 2026-12-31)."""

from datetime import UTC, datetime, timedelta

import wiener_rows
from wiener_api import repository
from wiener_api.services import control, launcher


def _queued(session, minutes_ago: int, runner: str = "local", **more):
    return wiener_rows.a_run(session, runner=runner, phase="queued",
                             submitted_at=datetime.now(UTC) - timedelta(minutes=minutes_ago), **more)


def test_the_oldest_queued_run_is_claimed_and_its_worker_owns_it(session):
    newer = _queued(session, 1)
    older = _queued(session, 5)
    claimed = launcher.claim_next()
    assert claimed is not None and claimed.id == older.id
    session.expire_all()
    row = repository.run(session, older.lab_id, older.id)
    assert row.phase == "launching" and row.pid_host == control.host()
    assert repository.run(session, newer.lab_id, newer.id).phase == "queued"


def test_nothing_queued_claims_nothing(session):
    wiener_rows.a_run(session, phase="running")
    assert launcher.claim_next() is None


def test_a_place_at_its_limit_is_skipped_and_the_next_place_is_claimed(session):
    wiener_rows.a_run(session, runner="local", phase="running")
    _queued(session, 9, runner="local")
    cluster = _queued(session, 2, runner="lab-hpc", executor="ssh")
    claimed = launcher.claim_next(at_once=lambda place: 1 if place == "local" else None)
    assert claimed is not None and claimed.id == cluster.id


def test_a_named_run_is_claimed_with_its_owner_too(session, a_run):
    """`launch(run_id)` claims the run it was given, as the loop's claim does."""
    claimed = launcher._claim(a_run.id)
    assert claimed is not None and claimed.pid_host == control.host()
