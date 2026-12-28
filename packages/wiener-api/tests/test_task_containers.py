"""A run's task containers do not outlive its head (0.0.6's open question).

Nextflow starts each step's container through the host's Docker and mounts the step's own folder,
inside the run's work folder. When the head dies with its worker, those containers keep running
unless something stops them."""

import wiener_rows
from wiener_api.services import containers, control, launcher


def _docker(listing: dict[str, list[str]], stopped: list[str]):
    def run(*args: str) -> str:
        if args[:2] == ("ps", "-q"):
            return "\n".join(listing) + "\n"
        if args[0] == "inspect":
            return "\n".join(f"{cid} {' '.join(listing[cid])}" for cid in args[3:]) + "\n"
        if args[0] == "stop":
            stopped.extend(args[1:])
            return ""
        raise AssertionError(args)
    return run


def test_only_the_runs_containers_are_stopped(a_run, monkeypatch):
    root = launcher.work_dir(a_run.id)
    stopped: list[str] = []
    monkeypatch.setattr(containers, "_docker", _docker({
        "c1": [f"{root}/work/a1/b2c3"],
        "c2": [f"{root}-other/work/x"],
        "c3": ["/var/run/docker.sock"],
    }, stopped))
    assert containers.stop_for(a_run.id) == 1
    assert stopped == ["c1"]


def test_a_worker_that_restarts_ends_its_own_dead_runs_and_stops_their_containers(
        session, monkeypatch):
    """Their head died with the worker's container, so they cannot finish; they read *running*
    until the heartbeat called them lost, with their steps still running."""
    monkeypatch.setattr(control, "host", lambda: "worker-a")
    mine = wiener_rows.a_run(session, phase="running", pid=999_999, pid_started_at=1.0,
                             pid_host="worker-a")
    theirs = wiener_rows.a_run(session, phase="running", pid=999_999, pid_started_at=1.0,
                               pid_host="worker-b")
    starting = wiener_rows.a_run(session, phase="launching", pid=999_999, pid_started_at=1.0,
                                 pid_host="worker-b")
    stopped: list[str] = []
    monkeypatch.setattr(containers, "stop_for", lambda run_id: stopped.append(run_id) or 0)
    launcher.end_interrupted()
    session.expire_all()
    from wiener_api.models import Run
    assert session.get(Run, mine.id).phase == "failed"
    assert session.get(Run, theirs.id).phase == "running"
    assert session.get(Run, starting.id).phase == "launching", "another worker's to end"
    assert stopped == [mine.id]
