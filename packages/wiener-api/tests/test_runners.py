"""Where runs execute (#618): the factory, the run's runner at submit and launch, the routes,
cleaning, and no shell beside a remote run."""

import io
import zipfile
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from wiener_api import runners, terminal
from wiener_api.runners.aws import AwsBatchRunner
from wiener_api.runners.local import LocalRunner
from wiener_api.runners.store import MemoryStore

RECORD = {"name": "lab-aws", "label": "Lab AWS", "kind": "awsbatch", "region": "eu-west-1",
          "queue": "comeni-queue", "bucket": "lab-bucket", "prefix": "comeni",
          "cli_path": "/home/ec2-user/miniconda/bin/aws", "access_key_id": "AKIAIOSFODNN7EXAMPLE",
          "secret_access_key": SecretStr("wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")}


def test_this_machine_is_always_there_and_a_good_record_becomes_its_runner():
    built = runners.configured([RECORD])
    assert isinstance(built.runners["local"], LocalRunner)
    aws = built.runners["lab-aws"]
    assert isinstance(aws, AwsBatchRunner) and aws.label == "Lab AWS"
    assert aws.store.uri("x") == "s3://lab-bucket/comeni/x"
    assert built.problems == {}


@pytest.mark.parametrize("change,why", [
    ({"secret_access_key": None}, "secret_access_key"),
    ({"kind": "k8s"}, "not a kind of runner"),
    ({"queue": "q'; exit"}, "queue"),
    ({"name": "local"}, "already taken"),
])
def test_a_record_that_cannot_be_built_is_left_out_and_says_why(change, why):
    built = runners.configured([{**RECORD, **change}])
    assert list(built.runners) == ["local"]
    [(name, problems)] = built.problems.items()
    assert why in problems[0].what


def test_the_shell_is_a_property_of_the_runners_class():
    assert runners.runner_class("local").console_shell
    assert not runners.runner_class("awsbatch").console_shell
    assert runners.runner_class("k8s") is None


@pytest.fixture
def aws(monkeypatch, session):
    """`lab-aws` configured, on a MemoryStore, so nothing reaches AWS; its row is there, as every
    run's place is (keys and one source)."""
    import wiener_rows

    wiener_rows.a_place(session, "lab-aws", kind="awsbatch")
    session.commit()
    store = MemoryStore("s3://lab-bucket/comeni")

    def built():
        made = runners.configured([RECORD])
        made.runners["lab-aws"].store = store
        return made

    monkeypatch.setattr(runners, "of_installation", built)
    return store


def _artifact(client) -> str:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("main.nf", "workflow {}\n")
    stored = client.post("/api/artifacts", files={"bundle": ("run.zip", buffer.getvalue())})
    return stored.json()["artifact_id"]


def test_a_run_is_submitted_to_a_configured_runner_and_never_to_an_unknown_one(client, aws):
    artifact = _artifact(client)
    refused = client.post("/api/runs", json={"artifact_id": artifact, "params": {},
                                             "runner": "elsewhere"})
    assert refused.status_code == 422 and "MW0104" in refused.text
    run_id = client.post("/api/runs", json={"artifact_id": artifact, "params": {},
                                            "runner": "lab-aws"}).json()["run_id"]
    row = next(r for r in client.get("/api/runs").json()["runs"] if r["id"] == run_id)
    assert (row["runner"], row["executor"]) == ("lab-aws", "awsbatch")
    local = client.post("/api/runs", json={"artifact_id": artifact, "params": {}}).json()["run_id"]
    row = next(r for r in client.get("/api/runs").json()["runs"] if r["id"] == local)
    assert (row["runner"], row["executor"]) == ("local", "local")


def test_the_runners_are_listed_with_where_their_copies_go(client, aws, monkeypatch):
    monkeypatch.setattr(runners, "of_installation", lambda: runners.Configured(
        {**runners.configured([RECORD]).runners},
        {"broken": [runners.Problem("secret_access_key: Field required")]}))
    page = client.get("/api/wiener/runners").json()
    assert [(r["name"], r["remote"], r["destination"]) for r in page["runners"]] == [
        ("local", False, ""), ("lab-aws", True, "s3://lab-bucket/comeni/")]
    assert page["runners"][1]["summary"] == "eu-west-1 · queue comeni-queue"
    assert page["runners"][1]["checked_at"] is None
    assert page["unusable"] == [{"name": "broken", "why": ["secret_access_key: Field required"]}]


def test_what_a_run_would_copy_is_counted_before_it_is_launched(client, aws, tmp_path,
                                                               monkeypatch):
    from wiener_api.settings import settings

    data = tmp_path / "data"
    data.mkdir()
    (data / "a.fq.gz").write_bytes(b"x" * 10)
    (data / "b.fq.gz").write_bytes(b"x" * 5)
    monkeypatch.setattr(settings, "data_roots", [data])
    staged = {"reads": {"stage": [{"sample": "S", "files": [str(data / "a.fq.gz"),
                                                         str(data / "b.fq.gz")]}]},
              "again": str(data / "a.fq.gz"), "n": 3}
    got = client.post("/api/wiener/runners/lab-aws/copies", json={"params": staged}).json()
    # What staging sends (audit 4, P3-1 #5): a file two parameters name has a place in each.
    assert got == {"destination": "s3://lab-bucket/comeni/", "in_place": 0, "files": 3, "bytes": 25,
                   "cannot": [], "downloads": 0, "refusals": []}
    refused = client.post("/api/wiener/runners/lab-aws/copies", json={"params": {
        **staged, "elsewhere": "/etc/passwd"}}).json()
    assert [r["code"] for r in refused["refusals"]] == ["MW0103"]
    local = client.post("/api/wiener/runners/local/copies", json={"params": {
        "again": str(data / "a.fq.gz")}}).json()
    assert (local["in_place"], local["files"]) == (1, 0)


def test_a_run_whose_runner_was_removed_fails_at_launch_and_is_never_run_elsewhere(
        a_run, session, tmp_path, monkeypatch):
    from wiener_api import repository
    from wiener_api.services import launcher
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id).mkdir(parents=True)
    import wiener_rows
    from wiener_api.models import Runner

    wiener_rows.a_place(session, "gone", kind="awsbatch")
    session.get(Runner, (a_run.lab_id, "gone")).removed_at = datetime.now(UTC)
    a_run.runner, a_run.executor = "gone", "awsbatch"
    session.commit()
    monkeypatch.setattr(runners, "of_installation", lambda: runners.configured([]))
    spawned = []
    monkeypatch.setattr(launcher, "_spawn", lambda argv, cwd, env=None: spawned.append(argv))
    assert launcher.launch(a_run.id) is False
    assert spawned == []
    assert repository.run(session, a_run.lab_id, a_run.id).phase == "failed"


def test_deleting_a_remote_run_deletes_its_copies(a_run, session, aws, tmp_path, monkeypatch):
    from wiener_api.services import deletion
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    aws.objects = {f"runs/{a_run.id}/inputs/a": b"", f"runs/{a_run.id}/work/b": b"",
                   "runs/other/inputs/c": b""}
    a_run.runner, a_run.executor, a_run.phase = "lab-aws", "awsbatch", "succeeded"
    session.commit()
    deletion.delete_run(a_run.id)
    assert list(aws.objects) == ["runs/other/inputs/c"]


def test_no_shell_opens_beside_a_remote_run(a_run, session, tmp_path, monkeypatch):
    from wiener_api.services import launcher
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    monkeypatch.setattr(settings, "api_token", "")
    launcher.work_dir(a_run.id).mkdir(parents=True)
    import wiener_rows

    wiener_rows.a_place(session, "lab-aws", kind="awsbatch")
    a_run.executor, a_run.runner = "awsbatch", "lab-aws"
    session.commit()
    client = TestClient(terminal.create_app())
    with (pytest.raises(Exception) as closed,
          client.websocket_connect(f"/api/runs/{a_run.id}/terminal/shell") as socket):
        socket.receive_bytes()
    assert "4409" in repr(closed.value) or getattr(closed.value, "code", None) == 4409
    assert not terminal._shell_allowed(a_run.id)
    a_run.executor = "local"
    session.commit()
    assert terminal._shell_allowed(a_run.id)



def test_a_check_is_remembered_and_shown_with_the_runner(client, aws, monkeypatch):
    from wiener_api.runners.aws import AwsBatchRunner

    monkeypatch.setattr(AwsBatchRunner, "check_service",
                        lambda self: [runners.Problem("queue comeni-queue is DISABLED")])
    checked = client.post("/api/wiener/runners/lab-aws/check").json()
    assert checked == {"name": "lab-aws", "ok": False,
                       "problems": ["queue comeni-queue is DISABLED"]}
    [aws_row] = [r for r in client.get("/api/wiener/runners").json()["runners"]
                 if r["name"] == "lab-aws"]
    assert aws_row["checked_at"] and aws_row["problems"] == ["queue comeni-queue is DISABLED"]


def test_an_unsaved_runner_is_checked_with_the_stored_secret_and_nothing_is_kept(
        client, monkeypatch):
    from comeni_core.settings import catalogue
    from wiener_api.runners.aws import AwsBatchRunner
    from wiener_api.services import installation as inst

    seen = []

    def check(self):
        seen.append(self.config.secret_access_key.get_secret_value())
        return []

    monkeypatch.setattr(AwsBatchRunner, "check", check)
    monkeypatch.setattr(inst, "installation", lambda: type("I", (), {
        "get": staticmethod(lambda s: [RECORD] if s is catalogue.RUNNERS else None)})())
    record = {k: (None if k == "secret_access_key" else v) for k, v in RECORD.items()}
    got = client.post("/api/wiener/runners/check",
                      json={"record": {**record, "region": "us-east-1"}})
    assert got.json() == {"name": "lab-aws", "ok": True, "problems": []}
    assert seen == [RECORD["secret_access_key"].get_secret_value()]
    # A new runner has no stored secret to fall back on, so a missing one is said, not checked.
    bad = client.post("/api/wiener/runners/check",
                      json={"record": {**record, "name": "new-aws"}}).json()
    assert bad["ok"] is False and bad["problems"][0].startswith("secret_access_key")


def test_a_place_s_runs_at_once_is_its_own_and_this_computer_s_is_the_setting():
    """The run queue in Postgres, goal 3: a full place's runs wait their turn. Unset is no limit,
    which is how runs went before."""
    built = runners.configured([{**RECORD, "at_once": 3}, {**RECORD, "name": "lab-aws-2"}],
                               here_at_once=2)
    assert built.runners["lab-aws"].at_once == 3
    assert built.runners["lab-aws-2"].at_once is None
    assert built.runners["local"].at_once == 2
    assert runners.configured([]).runners["local"].at_once is None


def test_the_worker_counts_each_place_against_its_own_limit(monkeypatch):
    from wiener_api import worker

    monkeypatch.setattr(runners, "of_installation",
                        lambda: runners.configured([{**RECORD, "at_once": 3}], here_at_once=2))
    limit = worker.places_at_once()
    assert (limit("local"), limit("lab-aws"), limit("a-place-since-removed")) == (2, 3, None)


def test_whether_a_worker_is_there_to_start_runs_is_its_own_question(client, monkeypatch):
    """The run queue in Postgres, goal 7: runs waiting with no worker look busy unless the page
    can say none is there. `None` when Redis cannot say. Its own route, apart from the places."""
    from wiener_api.services import control

    async def here():
        return {"worker-a"}

    async def nobody():
        return set()

    async def cannot_say():
        return None

    for present, said in ((here, True), (nobody, False), (cannot_say, None)):
        monkeypatch.setattr(control, "present_hosts", present)
        assert client.get("/api/wiener/workers").json() == {"present": said}


def test_the_places_are_the_database_s_and_never_ask_redis(client, monkeypatch):
    """Listing places is a read of a few rows: whether a worker is here is another fact, with
    its own route, asked only when it matters. A Redis that does not answer cannot slow it."""
    from wiener_api import jobs

    async def never():
        raise AssertionError("listing places asked Redis")

    monkeypatch.setattr(jobs, "pool", never)
    page = client.get("/api/wiener/runners").json()
    assert page["runners"] and "worker" not in page
