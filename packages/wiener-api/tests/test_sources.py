"""Cloud storage as a data source (#516): sources built from Settings, read-only routes, URIs a
run may name, and which place can read which source. No cloud: MemoryStores."""

import io
import os
import zipfile
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from wiener_api import runners, sources
from wiener_api.runners.aws import AwsBatchConfig, AwsBatchRunner
from wiener_api.runners.azure import AzureBatchConfig, AzureBatchRunner
from wiener_api.runners.local import LocalRunner
from wiener_api.runners.ssh import SshConfig, SshRunner
from wiener_api.runners.store import MemoryStore, StoreError
from wiener_api.services import launcher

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
    built = sources.configured([S3, AZ])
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
    assert local.cannot_read([s3, az]) == []
    assert aws.cannot_read([s3]) == [] and "S3 data only" in aws.cannot_read([az])[0]
    assert (
        azure.cannot_read([az]) == [] and "own storage account" in other_azure.cannot_read([az])[0]
    )
    assert "does not read cloud data yet" in ssh.cannot_read([s3])[0]
    second = sources.configured([{**S3, "name": "other", "access_key_id": "AKIAOTHEROTHEROTHER1"}])
    assert "different ones" in local.cannot_read([s3, second.sources["other"]])[0]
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
    assert launcher.paths_outside(params, [tmp_path], owned=owned) == ["s3://someone-else/x"]
    assert "s3://lab-data/runs/2026/S1_R1.fq.gz" in launcher.paths_outside(params, [tmp_path])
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
    client, offered, monkeypatch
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
    refused = client.post(
        "/api/runs", json={"artifact_id": artifact, "params": {"input": sheet}, "runner": "hpc"}
    )
    assert refused.status_code == 422 and "MW0106" in refused.text


def test_a_local_run_reading_a_source_gets_its_keys_in_the_environment_only(
    a_run, session, offered, tmp_path, monkeypatch
):
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    launcher.write_params(
        a_run.id, {"input": [{"sample": "S1", "fastq_1": "s3://lab-data/runs/2026/S1_R1.fq.gz"}]}
    )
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
    assert "s3://lab-data/runs/2026/S1_R1.fq.gz" in (workdir / "input.csv").read_text(), (
        "read in place"
    )
    for path in [p for p in workdir.rglob("*") if p.is_file()]:
        assert S3_KEY.encode() not in path.read_bytes(), path


def test_staged_cloud_samples_named_as_staging_would_are_read_in_place_by_pattern():
    built = _sources()
    samples = [
        {
            "sample": "S1",
            "files": ["s3://lab-data/runs/2026/S1_R1.fq.gz", "s3://lab-data/runs/2026/S1_R2.fq.gz"],
        }
    ]
    assert sources.in_place_pattern(samples, built) == (
        "s3://lab-data/runs/2026/*_R{1,2}.fq.gz",
        "",
    )
    built.sources["lab-bucket"].store.objects["2026/S9_R1.fq.gz"] = b"x"
    pattern, why = sources.in_place_pattern(samples, built)
    assert pattern is None and "S9_R1.fq.gz" in why, "another matching file would be read too"
    misnamed = [
        {
            "sample": "liver",
            "files": ["s3://lab-data/runs/2026/S1_R1.fq.gz", "s3://lab-data/runs/2026/S1_R2.fq.gz"],
        }
    ]
    pattern, why = sources.in_place_pattern(misnamed, built)
    assert pattern is None and "liver_R1.fq.gz" in why


def test_a_launched_run_reads_staged_cloud_samples_by_pattern_and_links_nothing(
    a_run, session, offered, tmp_path, monkeypatch
):
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    launcher.write_params(
        a_run.id,
        {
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
