"""A run that cannot go on says so, and why (audit 2: D3, D6, D7, D8, D11)."""

import os
import signal
import subprocess
import threading
from types import SimpleNamespace

import pytest
from comeni_core.data.dataset import DataFile, Dataset, Sample, stamp
from wiener_api.models import Run
from wiener_api.runners.aws import AwsBatchConfig, AwsBatchRunner
from wiener_api.runners.home import Homecoming
from wiener_api.runners.store import MemoryStore, StoreError
from wiener_api.services import launcher
from wiener_api.services.manifest import Manifest
from wiener_api.settings import settings
from wiener_files import sent
from wiener_places import KEY, OverSsh, programs


@pytest.fixture
def ready(client, a_run, session, tmp_path, monkeypatch):
    """A queued run with a file to read, and nothing spawned."""
    monkeypatch.setattr(launcher, "LAST_EVENT_SECONDS", 0.05)
    (settings.artifact_root / a_run.artifact_id).mkdir(parents=True, exist_ok=True)
    reads = tmp_path / "reads.fq"
    reads.write_text("ACGT")
    st = reads.stat()
    file = DataFile(at=str(reads), name="reads.fq", folder=str(tmp_path), size=4,
                    stamp=stamp(4, st.st_mtime_ns))
    sample = Sample(files=[file], name="S1$(id)", key="S1__id_", type_id="fastq.reads")
    sent(a_run, {"input": [{"sample": "S1__id_", "reads_1": str(reads)}]})
    Manifest(data=Dataset(samples=[sample])).write(launcher.work_dir(a_run.id))
    session.commit()
    spawned = []

    def spawn(argv, cwd, env=None):
        spawned.append(argv)
        return SimpleNamespace(pid=os.getpid(), wait=threading.Event().wait)

    monkeypatch.setattr(launcher, "_spawn", spawn)
    return SimpleNamespace(id=a_run.id, reads=reads, spawned=spawned)


def _on_aws(monkeypatch, store) -> AwsBatchRunner:
    runner = AwsBatchRunner(AwsBatchConfig(
        name="aws", region="eu-west-1", queue="q", bucket="lab-bucket",
        access_key_id="AKIAIOSFODNN7EXAMPLE", secret_access_key="x"), store=store,
        batch_client=object())
    monkeypatch.setattr(launcher, "runner_for", lambda run, *_: runner)
    return runner


def _shown(client, run_id) -> tuple[str, str]:
    """What the run's page reads, and the board's row agrees."""
    got = client.get(f"/api/runs/{run_id}").json()
    row = next(r for r in client.get("/api/runs").json()["runs"] if r["id"] == run_id)
    assert row["phase"] == got["phase"]
    return got["phase"], got["stopped"]


def test_a_run_keeps_what_it_read_and_where_it_went(ready, client, monkeypatch):
    store = MemoryStore("s3://lab/comeni")
    _on_aws(monkeypatch, store)
    assert launcher.launch(ready.id)
    got = client.get(f"/api/runs/{ready.id}/manifest").json()
    [sample] = got["data"]["samples"]
    assert (sample["name"], sample["key"]) == ("S1$(id)", "S1__id_")
    assert sample["files"][0]["stamp"] == stamp(4, ready.reads.stat().st_mtime_ns)
    [sent] = got["delivered"]
    assert sent["at"] == str(ready.reads) and sent["sample"] == "S1__id_"
    assert sent["read_at"] == f"s3://lab/comeni/runs/{ready.id}/inputs/input/S1__id_/reads.fq"


def test_a_failed_upload_ends_the_run_with_its_reason(ready, client, monkeypatch):
    """D8: it stayed *queued*, and the next restart ran it again, unasked."""
    class Full(MemoryStore):
        def put(self, path, key):
            super().put(path, key)
            raise StoreError("S3 refused to write in lab-bucket: QuotaExceeded")

    store = Full("s3://lab/comeni")
    _on_aws(monkeypatch, store)
    assert launcher.launch(ready.id) is False
    phase, why = _shown(client, ready.id)
    assert phase == "failed" and "MW0111" in why and "QuotaExceeded" in why
    assert ready.spawned == [] and launcher.launch(ready.id) is False, "and is not run again"


def test_a_file_that_changed_after_it_was_sent_stops_the_run(ready, client):
    ready.reads.write_text("ACGTACGT")
    assert launcher.launch(ready.id) is False
    phase, why = _shown(client, ready.id)
    assert phase == "failed" and "MW0110" in why and "reads.fq changed" in why
    assert ready.spawned == []


def test_a_file_that_is_gone_stops_the_run(ready, client):
    ready.reads.unlink()
    assert launcher.launch(ready.id) is False
    assert "reads.fq is gone" in _shown(client, ready.id)[1]


def test_nothing_is_locked_while_files_are_sent_and_a_cancel_is_heard(ready, client, monkeypatch):
    """D11: an upload held the run's row, so the page and the cancel waited for it."""
    sending, go_on = threading.Event(), threading.Event()

    class Slow(MemoryStore):
        def put(self, path, key):
            sending.set()
            assert go_on.wait(20)
            super().put(path, key)

    _on_aws(monkeypatch, Slow("s3://lab/comeni"))
    launched = []
    work = threading.Thread(target=lambda: launched.append(launcher.launch(ready.id)))
    work.start()
    assert sending.wait(20)
    stopped = client.post(f"/api/runs/{ready.id}/cancel", json={"who": "ana", "why": "oops"})
    assert stopped.status_code == 200, stopped.text
    go_on.set()
    work.join(20)
    assert launched == [False] and ready.spawned == []
    assert _shown(client, ready.id) == ("cancelled", "")


def test_nextflow_that_dies_before_it_speaks_ends_the_run(ready, client):
    """It read *launching* for good: nothing else would ever say otherwise."""
    assert launcher.launch(ready.id)
    launcher.head_ended(ready.id, 255, within=0.05)
    phase, why = _shown(client, ready.id)
    assert phase == "failed" and "before the pipeline started (exit 255)" in why


def test_a_lost_run_whose_nextflow_dies_ends_failed(ready, client):
    """A run the worker gave up on has not ended (audit 4, X6): when its Nextflow exits, that is
    what ends it, so it is failed with the reason, not lost for good."""
    from wiener_api import db
    from wiener_api.services import projection
    from wiener_api.settings import settings

    assert launcher.launch(ready.id)
    _post(ready.id, _secret(ready.id), {"event": "started"})
    with db.session_scope() as session:
        projection.give_up(session, settings.lab_id, ready.id, 10**13)
    assert _shown(client, ready.id)[0] == "lost"
    launcher.head_ended(ready.id, 1, within=0.05)
    phase, why = _shown(client, ready.id)
    assert phase == "failed" and "before it finished (exit 1)" in why


def test_a_run_that_said_how_it_ended_is_left_as_it_said(ready, client):
    assert launcher.launch(ready.id)
    secret = _secret(ready.id)
    for body in ({"event": "started"}, {"event": "completed", "metadata": {
            "workflow": {"success": True, "exitStatus": 0}}}):
        _post(ready.id, secret, body)
    launcher.head_ended(ready.id, 0, within=0.05)
    assert _shown(client, ready.id) == ("succeeded", "")


def _secret(run_id) -> str:
    from wiener_api import db

    with db.session_scope() as check:
        return check.get(Run, run_id).ingest_secret


def _post(run_id, secret, body) -> None:
    from wiener_api import db
    from wiener_api.services import projection

    with db.session_scope() as write:
        projection.record(write, settings.lab_id, run_id, {
            "runName": "x", "runId": "y", "utcTime": "2026-12-20T10:00:00Z", **body})


def test_a_launch_cut_off_by_a_restart_ends_and_is_not_repeated(ready, client, session):
    run = session.get(Run, ready.id)
    run.phase = "launching"
    session.commit()
    assert launcher.end_interrupted() == 1
    phase, why = _shown(client, ready.id)
    assert phase == "failed" and "restarted" in why
    assert launcher.end_interrupted() == 0


def test_a_restart_ends_only_the_launches_this_worker_claimed(ready, client, monkeypatch):
    """The run queue in Postgres, goal 4: the claiming worker is written at the claim, so one
    worker's restart leaves another worker's launch alone. Before, a launch had no host until
    its process started, and whichever worker restarted ended it."""
    from wiener_api.services import control

    monkeypatch.setattr(control, "host", lambda: "worker-a")
    assert launcher._claim(ready.id) is not None
    monkeypatch.setattr(control, "host", lambda: "worker-b")
    assert launcher.end_interrupted() == 0
    assert _shown(client, ready.id)[0] == "launching"
    monkeypatch.setattr(control, "host", lambda: "worker-a")
    assert launcher.end_interrupted() == 1, "its own worker, restarted, ends it"


def test_a_run_waiting_its_turn_is_not_taken_for_one_cut_off(ready, client):
    assert launcher.end_interrupted() == 0
    assert launcher.launch(ready.id)
    assert launcher.end_interrupted() == 0, "its process is this one, and alive"


# ---- results on a cluster ------------------------------------------------------------------

@pytest.fixture
def cluster(tmp_path, monkeypatch, ready):
    """A cluster whose Nextflow publishes two files, reached through the real rsync."""
    if subprocess.run(["sh", "-c", "command -v rsync"], capture_output=True).returncode:
        pytest.skip("rsync is not installed")
    down = programs(tmp_path, monkeypatch)
    (tmp_path / "hpc").mkdir()
    place = OverSsh(tmp_path / "hpc")
    monkeypatch.setattr(launcher, "runner_for", lambda run, *_: place.runner)
    workdir = launcher.work_dir(ready.id)
    run = SimpleNamespace(id=ready.id, ingest_secret="s", runner="hpc")
    place.runner.stage(run, {}, workdir)
    publish = ("mkdir -p results/star && echo counts > 'results/star/S1 counts.txt' && "
               "echo bam > results/star/S1.bam")
    place.runner.wrap(["sh", "-c", publish], run, workdir)
    monkeypatch.setenv("COMENI_SSH_KEY", KEY)
    before = signal.getsignal(signal.SIGTERM)
    yield SimpleNamespace(run=run, workdir=workdir, down=down, runner=place.runner,
                          there=tmp_path / "hpc/cluster" / "runs" / ready.id / "results")
    signal.signal(signal.SIGTERM, before)


def _results(client, run_id) -> dict:
    return client.get(f"/api/runs/{run_id}/results").json()


def test_results_that_come_home_whole_say_so(cluster, client):
    from wiener_api.runners import ssh_session

    assert Homecoming.of(cluster.workdir).state == "away", "until the copy has been tried"
    assert ssh_session.main(cluster.workdir) == 0
    got = _results(client, cluster.run.id)
    assert got["home"] == {"state": "home", "problem": "", "missing": 0, "published": 2}
    assert sorted(f["name"] for f in got["files"]) == ["S1 counts.txt", "S1.bam"]


def test_a_lost_copy_is_not_everything_the_run_made(cluster, client, session, monkeypatch):
    """D6: a copy that failed was shown as a success with fewer files, or none."""
    from wiener_api.runners import ssh_session

    real = ssh_session.Session.rsync

    def lost(self, *args):
        return 23 if args[-1].endswith("/results/") else real(self, *args)

    monkeypatch.setattr(ssh_session.Session, "rsync", lost)
    assert ssh_session.main(cluster.workdir) == 0, "the run itself succeeded"
    home = _results(client, cluster.run.id)["home"]
    assert home["state"] == "incomplete" and (home["missing"], home["published"]) == (2, 2)
    assert "2 of 2 files did not arrive from login.example.org" in home["problem"]
    # Fetched again, they arrive.
    monkeypatch.setattr(ssh_session.Session, "rsync", real)
    run = session.get(Run, cluster.run.id)
    run.phase = "succeeded"
    session.commit()
    asked = client.post(f"/api/runs/{cluster.run.id}/results/fetch")
    assert asked.status_code == 202, asked.text
    assert client.get(f"/api/runs/{cluster.run.id}/results.zip").status_code == 409
    launcher.fetch_results(cluster.run.id)
    assert _results(client, cluster.run.id)["home"]["state"] == "home"
    assert client.post(f"/api/runs/{cluster.run.id}/results/fetch").status_code == 409


def test_a_half_copy_is_seen_by_its_size(cluster, client, monkeypatch):
    from wiener_api.runners import ssh_session

    real = ssh_session.Session.rsync

    def half(self, *args):
        code = real(self, *args)
        if args[-1].endswith("/results/"):
            (cluster.workdir / "results/star/S1.bam").write_text("b")
        return code

    monkeypatch.setattr(ssh_session.Session, "rsync", half)
    ssh_session.main(cluster.workdir)
    home = _results(client, cluster.run.id)["home"]
    assert (home["state"], home["missing"], home["published"]) == ("incomplete", 1, 2)


def test_a_cluster_that_cannot_be_reached_is_said(cluster, client):
    from wiener_api.runners import ssh_session

    cluster.down.touch()
    assert ssh_session.main(cluster.workdir) == 255
    launcher.head_ended(cluster.run.id, 255, within=0.05)
    assert "exit 255" in _shown(client, cluster.run.id)[1]


def test_an_unheard_end_at_exit_zero_says_the_end_was_not_heard(ready, client):
    """Exit 0 is Nextflow saying it finished; what was lost is its report of how. *Stopped
    before it finished (exit 0)* contradicted itself (audit 5)."""
    assert launcher.launch(ready.id)
    _post(ready.id, _secret(ready.id), {"event": "started"})
    launcher.head_ended(ready.id, 0, within=0.05)
    phase, why = _shown(client, ready.id)
    assert "before it finished" not in why
    assert "its report of how it ended never arrived" in why
