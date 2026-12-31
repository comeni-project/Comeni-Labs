"""The run queue in Postgres: a worker claims the next run from the run table (spec 2026-12-31)."""

from datetime import UTC, datetime, timedelta

import wiener_rows
from wiener_api import repository
from wiener_api.services import control, launcher


def _queued(session, minutes_ago: int, runner: str = "local", **more):
    sent = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    return wiener_rows.a_run(session, runner=runner, phase="queued", submitted_at=sent, **more)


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


def _claimed_by(session, a_run, monkeypatch, owner: str) -> int:
    """`a_run`, claimed by `owner`; when, in ms."""
    import time

    monkeypatch.setattr(control, "host", lambda: owner)
    assert launcher._claim(a_run.id) is not None
    return int(time.time() * 1000)


def test_a_launch_whose_worker_is_gone_is_ended_once_it_has_waited_long_enough(session, a_run,
                                                                            monkeypatch):
    """The run queue in Postgres, goal 5: a worker that dies mid-launch and never comes back left
    its run `launching` for good. Any worker's heartbeat ends it, once its owner is absent and
    the lost-after time has passed since the claim."""
    from wiener_api import worker
    from wiener_api.services.installation import lost_after_ms

    claimed = _claimed_by(session, a_run, monkeypatch, "gone-worker")
    monkeypatch.setattr(control, "host", lambda: "this-worker")
    worker._beat_every_run(claimed + 60_000, present={"this-worker"})
    session.expire_all()
    assert repository.run(session, a_run.lab_id, a_run.id).phase == "launching", "too soon"
    worker._beat_every_run(claimed + lost_after_ms() + 60_000, present={"this-worker"})
    session.expire_all()
    assert repository.run(session, a_run.lab_id, a_run.id).phase == "failed"


def test_a_launch_whose_worker_is_here_or_unknown_is_left_alone(session, a_run, monkeypatch):
    from wiener_api import worker
    from wiener_api.services.installation import lost_after_ms

    claimed = _claimed_by(session, a_run, monkeypatch, "busy-worker")
    later = claimed + lost_after_ms() + 60_000
    worker._beat_every_run(later, present={"busy-worker"})
    worker._beat_every_run(later, present=None)  # Redis could not say: nothing is ended on a guess
    session.expire_all()
    assert repository.run(session, a_run.lab_id, a_run.id).phase == "launching"


def test_a_run_on_a_place_since_removed_is_claimed_and_ends_saying_why(session, tmp_path,
                                                                       monkeypatch):
    """It never waits: claimed like any other, its launch finds no such place and ends the run."""
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    orphan = _queued(session, 3, runner="lab-aws", executor="awsbatch")
    run = launcher.claim_next()
    assert run is not None and run.id == orphan.id
    assert launcher.launch_claimed(run) is False
    session.expire_all()
    assert repository.run(session, orphan.lab_id, orphan.id).phase == "failed"
