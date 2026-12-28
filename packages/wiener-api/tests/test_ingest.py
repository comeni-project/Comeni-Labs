"""Private event-ingest routing, admission, projection restoration, and sequence allocation."""

import json
from pathlib import Path

from support.api_routes import routes_of

FIXTURE = Path(__file__).parents[3] / "tests/fixtures/weblog/failing-run.jsonl"


def _paths(app) -> set[str]:
    """Every path an app serves, through the one walker (`support.api_routes`)."""
    return {path for path, _ in routes_of(app)}


def test_the_route_scan_sees_something():
    """A67 again: a scan that reaches nothing reports nothing. If FastAPI changes shape a
    third time, this fails rather than the two tests below quietly becoming decorative."""
    from wiener_api.main import create_app, create_ingest_app

    assert "/api/health" in _paths(create_app())
    assert _paths(create_ingest_app()), "no path found on the ingest app — _paths is blind"


def test_the_ingest_app_is_not_the_public_app(a_run):
    """§13.1. An ingest route mounted on the public app for convenience is the defect Plan 3A
    phase 6 found — an unauthenticated request reaching a filesystem path — one release later.

    Asserted **behaviourally as well as structurally**: the public app is asked for the route
    with a valid run id and the real secret, and must not have it."""
    from fastapi.testclient import TestClient
    from wiener_api.main import create_app, create_ingest_app

    assert not any(p.startswith("/events") for p in _paths(create_app()))
    assert any(p.startswith("/events") for p in _paths(create_ingest_app()))

    body = json.loads(FIXTURE.read_text().splitlines()[0])
    served = TestClient(create_app()).post(
        f"/events/{a_run.id}/{a_run.ingest_secret}", json=body
    )
    assert served.status_code == 404, "the public app served an ingest POST"


def test_a_wrong_secret_is_refused(ingest_client, a_run):
    body = json.loads(FIXTURE.read_text().splitlines()[0])
    assert ingest_client.post(f"/events/{a_run.id}/not-the-secret", json=body).status_code == 404


def test_replaying_the_capture_through_http_gives_the_folded_state(ingest_client, a_run, session):
    """The projection must agree with the fold — §7.1."""
    from wiener_api.models import Run

    for line in FIXTURE.read_text().splitlines():
        if line.strip():
            r = ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}",
                                   json=json.loads(line))
            assert r.status_code == 204
    assert session.get(Run, a_run.id).phase == "failed"


def test_projection_matches_replay(ingest_client, a_run, session):
    """§7.1: `run_task` and `run.phase` are a **cache with a rebuild path**, and this is the
    test that says the cache agrees with the fold.

    As the plan wrote it, this only called `state_of` — which *is* the replay — and checked
    two counts, so it would have passed with the projection tables empty or wrong. It now
    compares what was cached against what the record folds to.
    """
    from wiener_api import repository
    from wiener_api.services.projection import state_of

    for line in FIXTURE.read_text().splitlines():
        if line.strip():
            ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}", json=json.loads(line))

    folded = state_of(session, a_run.lab_id, a_run.id)
    assert folded.counts.succeeded == 2 and folded.counts.failed == 1

    cached_run = repository.run(session, a_run.lab_id, a_run.id)
    assert cached_run.phase == folded.phase, (
        f"run.phase is {cached_run.phase!r} and the record folds to {folded.phase!r}"
    )
    for task in folded.tasks.values():
        row = repository.task(session, a_run.lab_id, a_run.id, task.task_id)
        assert row is not None, f"task {task.task_id} is in the fold and not in run_task"
        assert (row.status, row.latest_exit) == (task.status, task.latest_exit), (
            f"run_task {task.task_id} cached {row.status!r}/{row.latest_exit!r}; "
            f"the record folds to {task.status!r}/{task.latest_exit!r}"
        )
        assert [a["n"] for a in row.attempts] == [a.n for a in task.attempts]


def _post_all(ingest_client, a_run, fixture=FIXTURE) -> int:
    lines = [line for line in fixture.read_text().splitlines() if line.strip()]
    for line in lines:
        response = ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}",
                                      json=json.loads(line))
        assert response.status_code == 204
    return len(lines)


def test_ingest_never_replays_the_run(ingest_client, a_run, monkeypatch):
    """Issue 282: every event replayed the run's whole record to learn the state before it —
    O(n²) over a run, and each ingest slower than the last. The state before an event is
    restored from the projection; the replay is the rebuild, never the ingest path."""
    from wiener_api.services import projection

    def replayed(*args, **kwargs):
        raise AssertionError("ingest replayed the run's record")

    monkeypatch.setattr(projection, "state_of", replayed)
    assert _post_all(ingest_client, a_run) > 3


def test_ingest_reads_only_the_task_an_event_touches(ingest_client, a_run, session, monkeypatch):
    """#566. Restoring the whole projection to fold one event read every `run_task` row, so an
    ingest cost O(tasks): 26.7 ms an event at 3.3k tasks. Ingest folds against the run's facts
    and the one task the event describes; what it writes still restores to the replay."""
    from wiener_api import repository
    from wiener_api.services import projection

    def every_task(*args, **kwargs):
        raise AssertionError("ingest loaded every task of the run")

    with monkeypatch.context() as patched:
        patched.setattr(repository, "tasks", every_task)
        assert _post_all(ingest_client, a_run) > 3
    restored = projection.restored(session, a_run.lab_id, a_run.id)
    assert restored.tasks, "no task projected: this would compare nothing"
    assert restored == projection.state_of(session, a_run.lab_id, a_run.id)


def test_the_projection_restores_the_folded_state_at_every_event(ingest_client, a_run, session):
    """The projection now stands in for the replay, so it has to hold everything the fold
    needs: what it restores must be what the record folds to, after every event — the whole
    `RunState`, not a few of its fields."""
    from wiener_api.services import projection

    lines = [line for line in FIXTURE.read_text().splitlines() if line.strip()]
    assert lines, "no events: this would compare nothing"
    for line in lines:
        ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}", json=json.loads(line))
        assert projection.restored(session, a_run.lab_id, a_run.id) == projection.state_of(
            session, a_run.lab_id, a_run.id
        )


def test_seq_is_allocated_from_the_run_in_the_order_received(ingest_client, a_run, session):
    """Issue 282: `seq` was `max + 1` with no lock, so two writers could take the same number.
    It is taken from the locked run row, ingest, heartbeat and cancel alike."""
    from wiener_api import repository
    from wiener_api.services import projection

    count = _post_all(ingest_client, a_run)
    projection.beat(session, a_run.lab_id, a_run.id, at_ms=1_800_000_000_000)
    seqs = [row.seq for row in repository.events(session, a_run.lab_id, a_run.id)]
    assert seqs == list(range(count + 1))
    assert repository.run(session, a_run.lab_id, a_run.id).last_seq == count


def test_the_ingest_route_does_not_block_the_event_loop():
    """It does blocking database work; as `async def` it held the one event loop while it did,
    so every other post waited. A plain `def` runs in FastAPI's thread pool."""
    import inspect

    from wiener_api.routes import ingest

    assert not inspect.iscoroutinefunction(ingest.ingest)


# ── a refused event is answered (audit 5) ────────────────────────────────────────────────


def test_an_event_of_unknown_kind_is_refused_with_422(ingest_client, a_run):
    got = ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}",
                             json={"event": "teleported"})
    assert got.status_code == 422
    assert got.json()["detail"].startswith("MW0001")


def test_an_event_with_an_unknown_status_is_refused_with_422(ingest_client, a_run):
    got = ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}", json={
        "event": "process_completed", "trace": {"task_id": 1, "status": "VAPOURISED"}})
    assert got.status_code == 422
    assert got.json()["detail"].startswith("MW0003")
