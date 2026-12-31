"""Cloud storage as a data source (#516): sources built from Settings, read-only routes, URIs a
run may name, and which place can read which source. No cloud: MemoryStores."""

import io
import os
import zipfile
from types import SimpleNamespace

import pytest
from comeni_core.data.params import StagedSample
from pydantic import SecretStr
from wiener_api import runners, sources
from wiener_api.runners.aws import AwsBatchConfig, AwsBatchRunner
from wiener_api.runners.azure import AzureBatchConfig, AzureBatchRunner
from wiener_api.runners.local import LocalRunner
from wiener_api.runners.ssh import SshConfig, SshRunner
from wiener_api.runners.store import MemoryStore, StoreError
from wiener_api.services import admission, launcher
from wiener_files import sent

S3_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
S3 = {
    "name": "lab-bucket",
    "label": "Lab bucket",
    "kind": "s3",
    "region": "eu-west-1",
    "bucket": "lab-data",
    "prefix": "runs",
    "access_key_id": "AKIAIOSFODNN7EXAMPLE",
    "secret_access_key": SecretStr(S3_KEY),
}
AZ = {
    "name": "lab-blob",
    "label": "Lab blob",
    "kind": "azure",
    "storage_account": "labstore",
    "storage_account_key": SecretStr("azurekeyazurekey"),
    "container": "data",
    "prefix": "",
}


def _store():
    store = MemoryStore("s3://lab-data/runs")
    store.objects = {
        "2026/S1_R1.fq.gz": b"@r1\nACGT\n" * 10,
        "2026/S1_R2.fq.gz": b"@r2\nTTTT\n",
        "2026/qc/report.html": b"<html>",
        "readme.txt": b"hello",
    }
    return store


def _sources():
    built = sources.configured([S3, AZ])
    built.sources["lab-bucket"].store = _store()
    built.sources["lab-blob"].store = MemoryStore("az://data")
    return built


def test_a_source_is_built_from_its_record_and_owns_only_its_folder():
    built = sources.configured([S3, AZ, {**S3, "name": "broken", "bucket": "Bad_Bucket"}])
    s3, az = built.sources["lab-bucket"], built.sources["lab-blob"]
    assert s3.uri_root == "s3://lab-data/runs/" and az.uri_root == "az://data/"
    assert s3.owns("s3://lab-data/runs/2026/a.fq.gz") and not s3.owns("s3://lab-data/other/a")
    assert s3.key_of("s3://lab-data/runs/2026/a.fq.gz") == "2026/a.fq.gz"
    with pytest.raises(StoreError):
        s3.key_of("s3://lab-data/runs/../secrets/x")
    assert "bucket" in built.problems["broken"][0].what
    assert (
        built.owner("s3://lab-data/runs/2026/x") is s3 and built.owner("s3://elsewhere/x") is None
    )


def test_each_place_says_which_sources_it_reads_and_why_not():
    built = _sources()
    s3, az = built.sources["lab-bucket"], built.sources["lab-blob"]
    aws = AwsBatchRunner(
        AwsBatchConfig(
            name="lab-aws",
            region="eu-west-1",
            queue="q",
            bucket="lab-runs",
            access_key_id="AKIAIOSFODNN7EXAMPLE",
            secret_access_key="x",
        ),
        store=MemoryStore(),
    )
    azure = AzureBatchRunner(
        AzureBatchConfig(
            name="lab-az",
            location="westeurope",
            batch_account="labbatch",
            batch_account_key="k",
            storage_account="labstore",
            storage_account_key="k",
            container="runs",
        ),
        store=MemoryStore(),
    )
    other_azure = AzureBatchRunner(
        azure.config.model_copy(update={"storage_account": "otherstore"}), store=MemoryStore()
    )
    ssh = SshRunner(
        SshConfig(
            name="hpc",
            host="login.example.org",
            user="ana",
            host_key="login.example.org ssh-ed25519 " + "A" * 68,
            private_key="-----BEGIN OPENSSH PRIVATE KEY-----\nx\n-----END OPENSSH PRIVATE KEY-----",
            remote_root="/scratch/ana",
        )
    )
    local = LocalRunner()
    # A named cloud file is a signed link everywhere a place cannot read the bucket itself.
    for runner in (local, ssh, other_azure):
        assert runner.cloud_input(s3, "s3://lab-data/runs/2026/S1_R1.fq.gz").startswith(
            "https://memory.invalid/")
    assert aws.cloud_input(s3, "s3://lab-data/runs/2026/S1_R1.fq.gz") == (
        "s3://lab-data/runs/2026/S1_R1.fq.gz"), "AWS Batch reads S3 itself"
    assert aws.cloud_input(az, "az://data/x.fq.gz").startswith("https://")
    assert azure.cloud_input(az, "az://data/x.fq.gz") == "az://data/x.fq.gz"
    # Only a saved direct pipeline's pattern needs a place that reads the bucket with keys.
    assert local.reads_pattern(s3) is None and local.reads_pattern(az) is None
    assert aws.reads_pattern(s3) is None and "S3 data only" in aws.reads_pattern(az)
    assert azure.reads_pattern(az) is None
    assert "own storage account" in other_azure.reads_pattern(az)
    assert "rebuild it" in ssh.reads_pattern(s3)
    env = local.source_environment([s3, az])
    assert (
        env["AWS_SECRET_ACCESS_KEY"] == S3_KEY and env["AZURE_STORAGE_ACCOUNT_NAME"] == "labstore"
    )
    assert aws.source_environment([s3]) == {}, "AWS Batch reads S3 with its own key"


def test_paths_outside_accepts_only_urls_a_source_owns(tmp_path):
    built = _sources()
    params = {
        "input": [{"sample": "S1", "fastq_1": "s3://lab-data/runs/2026/S1_R1.fq.gz"}],
        "other": "s3://someone-else/x",
        "local": str(tmp_path / "a.fa"),
    }
    owned = lambda uri: built.owner(uri) is not None  # noqa: E731
    assert admission.paths_outside(params, [tmp_path], owned=owned) == ["s3://someone-else/x"]
    assert "s3://lab-data/runs/2026/S1_R1.fq.gz" in admission.paths_outside(params, [tmp_path])
    assert launcher.cloud_uris(params) == [
        "s3://lab-data/runs/2026/S1_R1.fq.gz",
        "s3://someone-else/x",
    ]


# ---- the routes ----------------------------------------------------------------------------


@pytest.fixture
def offered(monkeypatch):
    built = _sources()
    monkeypatch.setattr(sources, "of_installation", lambda: built)
    return built


def test_sources_are_listed_and_a_folder_browsed_with_full_uris(client, offered):
    page = client.get("/api/wiener/sources").json()
    assert [(s["name"], s["uri"]) for s in page["sources"]] == [
        ("lab-blob", "az://data/"),
        ("lab-bucket", "s3://lab-data/runs/"),
    ]
    root = client.get("/api/wiener/sources/lab-bucket/browse").json()
    assert [f["name"] for f in root["folders"]] == ["2026"]
    assert [(f["name"], f["uri"]) for f in root["files"]] == [
        ("readme.txt", "s3://lab-data/runs/readme.txt")
    ]
    inside = client.get(
        "/api/wiener/sources/lab-bucket/browse", params={"uri": "s3://lab-data/runs/2026/"}
    ).json()
    assert [f["name"] for f in inside["files"]] == ["S1_R1.fq.gz", "S1_R2.fq.gz"]
    assert inside["folders"][0]["uri"] == "s3://lab-data/runs/2026/qc/"
    assert inside["files"][0]["size"] == 90 and inside["files"][0]["version"]
    outside = client.get(
        "/api/wiener/sources/lab-bucket/browse", params={"uri": "s3://lab-data/other/"}
    )
    assert outside.status_code == 422
    assert client.get("/api/wiener/sources/nothing/browse").status_code == 404


def test_a_head_is_the_first_bytes_only_and_capped_at_the_scans_limit(client, offered):
    got = client.post(
        "/api/wiener/sources/lab-bucket/head",
        json={"uri": "s3://lab-data/runs/2026/S1_R1.fq.gz", "size": 4},
    )
    assert got.status_code == 200 and got.content == b"@r1\n"
    too_big = client.post(
        "/api/wiener/sources/lab-bucket/head",
        json={"uri": "s3://lab-data/runs/2026/S1_R1.fq.gz", "size": sources.HEAD_LIMIT + 1},
    )
    assert too_big.status_code == 422
    elsewhere = client.post(
        "/api/wiener/sources/lab-bucket/head", json={"uri": "s3://x/y", "size": 4}
    )
    assert elsewhere.status_code == 422


def _artifact(client) -> str:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("main.nf", "workflow {}\n")
    return client.post("/api/artifacts", files={"bundle": ("run.zip", buffer.getvalue())}).json()[
        "artifact_id"
    ]


def test_a_run_reads_cloud_data_only_where_its_place_can_and_never_staged(
    client, offered, monkeypatch, session
):
    from wiener_api.services import artifacts

    artifact = _artifact(client)
    monkeypatch.setattr(artifacts, "declared_holes", lambda _: {"input"})
    import wiener_api.routes.runs as runs_route

    monkeypatch.setattr(runs_route, "declared_holes", lambda _: {"input"})
    sheet = [{"sample": "S1", "fastq_1": "s3://lab-data/runs/2026/S1_R1.fq.gz"}]
    ok = client.post("/api/runs", json={"artifact_id": artifact, "params": {"input": sheet}})
    assert ok.status_code == 202, ok.text
    elsewhere = client.post(
        "/api/runs",
        json={
            "artifact_id": artifact,
            "params": {"input": [{"sample": "S1", "fastq_1": "s3://someone-else/S1.fq.gz"}]},
        },
    )
    assert elsewhere.status_code == 422 and "MW0103" in elsewhere.text
    staged = client.post(
        "/api/runs",
        json={
            "artifact_id": artifact,
            "params": {
                "input": {
                    "stage": [{"sample": "S1", "files": ["s3://lab-data/runs/2026/S1_R1.fq.gz"]}]
                }
            },
        },
    )
    assert staged.status_code == 422 and "MW0108" in staged.text
    ssh_record = {
        "name": "hpc",
        "kind": "ssh",
        "host": "login.example.org",
        "user": "ana",
        "host_key": "login.example.org ssh-ed25519 " + "A" * 68,
        "remote_root": "/scratch/ana",
        "private_key": SecretStr(
            "-----BEGIN OPENSSH PRIVATE KEY-----\nx\n-----END OPENSSH PRIVATE KEY-----"
        ),
    }
    monkeypatch.setattr(runners, "of_installation", lambda: runners.configured([ssh_record]))
    import wiener_rows

    wiener_rows.a_place(session, "hpc", kind="ssh")
    session.commit()
    on_cluster = client.post(
        "/api/runs", json={"artifact_id": artifact, "params": {"input": sheet}, "runner": "hpc"}
    )
    assert on_cluster.status_code == 202, "a sheet's cloud cells reach a cluster as links (#652)"
    pattern = {"stage": [{"sample": "S1", "files": ["s3://lab-data/runs/2026/S1_R1.fq.gz",
                                                    "s3://lab-data/runs/2026/S1_R2.fq.gz"]}]}
    refused = client.post(
        "/api/runs", json={"artifact_id": artifact, "params": {"input": pattern}, "runner": "hpc"}
    )
    assert refused.status_code == 422 and "MW0106" in refused.text and "rebuild" in refused.text


def test_a_saved_direct_patterns_keys_reach_the_environment_only(
    a_run, session, offered, tmp_path, monkeypatch
):
    """A saved direct pipeline's cloud pattern still needs the source's keys on this machine:
    in Nextflow's environment, never in the run's folder (audit D3)."""
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    sent(a_run, {"reads": {"stage": [{"sample": "S1", "files": [
        "s3://lab-data/runs/2026/S1_R1.fq.gz", "s3://lab-data/runs/2026/S1_R2.fq.gz"]}]}})
    session.commit()
    seen = {}
    monkeypatch.setattr(
        launcher,
        "_spawn",
        lambda argv, cwd, env=None: seen.update(env=env) or SimpleNamespace(pid=os.getpid()),
    )
    assert launcher.launch(a_run.id)
    assert seen["env"]["AWS_SECRET_ACCESS_KEY"] == S3_KEY
    workdir = launcher.work_dir(a_run.id)
    for path in [p for p in workdir.rglob("*") if p.is_file()]:
        assert S3_KEY.encode() not in path.read_bytes(), path


def test_staged_cloud_samples_named_as_staging_would_are_read_in_place_by_pattern():
    built = _sources()
    samples = [StagedSample(
        sample="S1",
        files=["s3://lab-data/runs/2026/S1_R1.fq.gz", "s3://lab-data/runs/2026/S1_R2.fq.gz"])]
    assert sources.in_place_pattern(samples, built) == (
        "s3://lab-data/runs/2026/*_R{1,2}.fq.gz",
        "",
    )
    built.sources["lab-bucket"].store.objects["2026/S9_R1.fq.gz"] = b"x"
    pattern, why = sources.in_place_pattern(samples, built)
    assert pattern is None and "S9_R1.fq.gz" in why, "another matching file would be read too"
    misnamed = [StagedSample(
        sample="liver",
        files=["s3://lab-data/runs/2026/S1_R1.fq.gz", "s3://lab-data/runs/2026/S1_R2.fq.gz"])]
    pattern, why = sources.in_place_pattern(misnamed, built)
    assert pattern is None and "liver_R1.fq.gz" in why


def test_a_launched_run_reads_staged_cloud_samples_by_pattern_and_links_nothing(
    a_run, session, offered, tmp_path, monkeypatch
):
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    sent(a_run, {
            "reads": {
                "stage": [
                    {
                        "sample": "S1",
                        "files": [
                            "s3://lab-data/runs/2026/S1_R1.fq.gz",
                            "s3://lab-data/runs/2026/S1_R2.fq.gz",
                        ],
                    }
                ]
            }
        },
    )
    session.commit()
    monkeypatch.setattr(
        launcher, "_spawn", lambda argv, cwd, env=None: SimpleNamespace(pid=os.getpid())
    )
    assert launcher.launch(a_run.id)
    import json

    written = json.loads(launcher.params_path(a_run.id).read_text())
    assert written["reads"] == "s3://lab-data/runs/2026/*_R{1,2}.fq.gz"
    assert not (launcher.work_dir(a_run.id) / "reads").exists(), "nothing staged on this machine"


def test_a_sources_signed_link_is_its_stores_and_only_for_its_own_objects():
    built = _sources()
    s3 = built.sources["lab-bucket"]
    link = s3.signed_link("s3://lab-data/runs/2026/S1_R1.fq.gz")
    assert link == s3.store.signed_url("2026/S1_R1.fq.gz", sources.LINK_TTL)
    assert sources.LINK_TTL.total_seconds() == 7 * 24 * 3600
    with pytest.raises(StoreError):
        s3.signed_link("s3://someone-else/x.fq.gz")


def test_staging_hands_each_cloud_cell_and_file_as_its_places_input(tmp_path):
    """A sheet cell or a single file in the cloud becomes what the place reads; a local path
    is placed as before; a saved direct pipeline's pattern passes untouched."""
    built = _sources()
    staged = LocalRunner().stage(None, {
        "input": [{"sample": "S1", "reads_1": "s3://lab-data/runs/2026/S1_R1.fq.gz",
                   "reads_2": "s3://lab-data/runs/2026/S1_R2.fq.gz"}],
        "fasta": "s3://lab-data/runs/readme.txt",
        "reads": {"pattern": "s3://lab-data/runs/2026/*_R{1,2}.fq.gz"},
    }, tmp_path, built).params
    sheet = (tmp_path / "input.csv").read_text()
    assert "https://memory.invalid/" in sheet and "s3://" not in sheet
    assert staged["fasta"].startswith("https://memory.invalid/")
    assert staged["reads"] == "s3://lab-data/runs/2026/*_R{1,2}.fq.gz"


def test_a_launched_run_reads_cloud_cells_through_links_and_no_keys(
    a_run, session, offered, tmp_path, monkeypatch
):
    """#651, audit D3: the sheet's cloud cells are signed links, and no key reaches Nextflow's
    environment or the run's folder."""
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    sent(a_run, {"input": [{"sample": "S1", "fastq_1": "s3://lab-data/runs/2026/S1_R1.fq.gz"}]}
    )
    session.commit()
    seen = {}
    monkeypatch.setattr(
        launcher,
        "_spawn",
        lambda argv, cwd, env=None: seen.update(env=env) or SimpleNamespace(pid=os.getpid()),
    )
    assert launcher.launch(a_run.id)
    assert "AWS_SECRET_ACCESS_KEY" not in seen["env"]
    workdir = launcher.work_dir(a_run.id)
    assert "https://memory.invalid/" in (workdir / "input.csv").read_text()
    for path in [p for p in workdir.rglob("*") if p.is_file()]:
        assert S3_KEY.encode() not in path.read_bytes(), path


def test_a_run_whose_cloud_file_cannot_be_read_is_refused_naming_its_source(
    a_run, session, offered, tmp_path, monkeypatch
):
    """Signing never fails on wrong keys, so the launch reads one byte of each source first."""
    from wiener_api.models import RunPhase
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    sent(a_run, {"input": [{"sample": "S1", "fastq_1": "s3://lab-data/runs/2026/gone.fq.gz"}]}
    )
    session.commit()
    spawned = []
    monkeypatch.setattr(launcher, "_spawn", lambda *a, **k: spawned.append(a))
    assert launcher.launch(a_run.id) is False
    assert spawned == []
    session.expire_all()
    assert session.get(type(a_run), a_run.id).phase == RunPhase.FAILED


def test_the_copies_preview_says_which_cloud_files_a_place_downloads(client, offered):
    """#654: on this machine Nextflow downloads each cloud file into the run's work folder; on
    AWS Batch the steps read S3 themselves. The run page says which, before the run is sent."""
    sheet = {"input": [{"sample": "S1", "fastq_1": "s3://lab-data/runs/2026/S1_R1.fq.gz"}]}
    here = client.post("/api/wiener/runners/local/copies", json={"params": sheet}).json()
    assert (here["downloads"], here["in_place"], here["files"]) == (1, 0, 0)


def test_a_place_that_reads_the_bucket_itself_gets_the_uri_and_others_a_link():
    built = _sources()
    s3, az = built.sources["lab-bucket"], built.sources["lab-blob"]
    local = LocalRunner()
    assert local.reads_bucket(s3) is False and local.reads_bucket(az) is False
    aws = AwsBatchRunner(AwsBatchConfig(name="a", region="eu-west-1", queue="q", bucket="lab-runs",
                                        access_key_id="AKIAIOSFODNN7EXAMPLE",
                                        secret_access_key="x"), store=MemoryStore())
    assert aws.reads_bucket(s3) is True and aws.reads_bucket(az) is False


def test_the_launchs_cloud_read_holds_no_database_lock(a_run, session, offered, tmp_path,
                                                       monkeypatch):
    """Final review: the one-byte read of each source is a network call, so it is made before the
    run's row is locked, as `RunRef` keeps storage calls out of a lock."""
    from contextlib import contextmanager

    from wiener_api import db
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    sent(a_run, {"input": [{"sample": "S1", "fastq_1": "s3://lab-data/runs/2026/S1_R1.fq.gz"}]}
    )
    session.commit()
    open_scopes = []
    real_scope = db.session_scope

    @contextmanager
    def tracked():
        open_scopes.append(1)
        try:
            with real_scope() as inner:
                yield inner
        finally:
            open_scopes.pop()

    monkeypatch.setattr(db, "session_scope", tracked)
    store = offered.sources["lab-bucket"].store
    real_head = store.head
    read_inside = []
    monkeypatch.setattr(store, "head", lambda key, size: read_inside.append(bool(open_scopes))
                        or real_head(key, size))
    monkeypatch.setattr(launcher, "_spawn",
                        lambda argv, cwd, env=None: SimpleNamespace(pid=os.getpid()))
    assert launcher.launch(a_run.id)
    assert read_inside == [False], "the source was read inside the locked transaction"


def test_a_source_s_check_is_kept_as_a_source_s_not_a_place_s(client, offered, session,
                                                              monkeypatch):
    """Keys and one source: a source's check was kept in the places' table under `source:<name>`,
    one free-text column for two kinds. Each kind has its own table now."""
    from wiener_api.models import RunnerCheck, SourceCheck
    from wiener_api.settings import settings

    monkeypatch.setattr(type(offered.sources["lab-bucket"]), "check", lambda self: [])
    assert client.post("/api/wiener/sources/lab-bucket/check").json()["ok"] is True
    session.expire_all()
    assert session.get(SourceCheck, (settings.lab_id, "lab-bucket")) is not None
    assert session.query(RunnerCheck).count() == 0
    listed = client.get("/api/wiener/sources").json()["sources"]
    assert next(s for s in listed if s["name"] == "lab-bucket")["checked_at"] is not None
