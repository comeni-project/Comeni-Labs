"""AWS Batch as a Runner (#618): staging uploads, site facts with no secret, credentials only in
the process environment, cleaning, and the queue check. No AWS: a MemoryStore and a stand-in
Batch client."""

import os
from types import SimpleNamespace

import pytest
from botocore.exceptions import ClientError
from pydantic import ValidationError
from wiener_api.runners.aws import AwsBatchConfig, AwsBatchRunner
from wiener_api.runners.store import MemoryStore
from wiener_files import sent

SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
CONFIG = dict(name="lab-aws", region="eu-west-1", queue="comeni-queue", bucket="lab-bucket",
              access_key_id="AKIAIOSFODNN7EXAMPLE", secret_access_key=SECRET)


class _Batch:
    def __init__(self, queues=None, refuse=None):
        self.queues, self.refuse = queues, refuse

    def describe_job_queues(self, jobQueues):  # noqa: N803 — boto3's own argument name
        if self.refuse:
            raise ClientError({"Error": {"Code": self.refuse}}, "DescribeJobQueues")
        return {"jobQueues": self.queues or []}


def _runner(store=None, batch=None, **over):
    return AwsBatchRunner(AwsBatchConfig(**{**CONFIG, **over}),
                          store=store or MemoryStore("s3://lab-bucket/comeni"),
                          batch_client=batch or _Batch([{"state": "ENABLED", "status": "VALID"}]))


RUN = SimpleNamespace(id="r1")


def test_the_executor_facts_name_the_queue_and_region_and_never_the_secret():
    runner = _runner()
    text = runner.site_config(RUN)
    assert "process.queue = 'comeni-queue'" in text and "region = 'eu-west-1'" in text
    assert SECRET not in text and CONFIG["access_key_id"] not in text
    assert runner.environment()["AWS_SECRET_ACCESS_KEY"] == SECRET
    assert runner.profile == "awsbatch"
    assert runner.work_uri(RUN, None) == "s3://lab-bucket/comeni/runs/r1/work"
    assert not runner.console_shell


@pytest.mark.parametrize("field,value", [
    ("queue", "q'; exit"), ("region", "eu-west-1'\n"), ("cli_path", "aws; rm -rf /"),
    ("bucket", "Lab_Bucket"), ("name", "Lab AWS"), ("access_key_id", "akia lower"),
])
def test_a_value_that_could_become_groovy_is_refused(field, value):
    with pytest.raises(ValidationError):
        AwsBatchConfig(**{**CONFIG, field: value})


def test_inputs_are_uploaded_and_the_parameters_rewritten(tmp_path):
    reads = tmp_path / "data"
    reads.mkdir()
    for name in ("S1_R1.fq.gz", "S1_R2.fq.gz", "ref.fa"):
        (reads / name).write_bytes(name.encode())
    store = MemoryStore("s3://lab-bucket/comeni")
    workdir = tmp_path / "run"
    workdir.mkdir()
    staged = _runner(store).stage(RUN, {
        "reads": {"stage": [{"sample": "S1", "files": [str(reads / "S1_R1.fq.gz"),
                                                        str(reads / "S1_R2.fq.gz")]}]},
        "input": [{"sample": "S1", "fastq_1": str(reads / "S1_R1.fq.gz"), "strand": "auto"}],
        "fasta": str(reads / "ref.fa"),
        "min_len": 20,
    }, workdir).params
    assert staged["reads"] == "s3://lab-bucket/comeni/runs/r1/inputs/reads/*_R{1,2}.*"
    assert staged["fasta"] == "s3://lab-bucket/comeni/runs/r1/inputs/fasta/ref.fa"
    assert staged["min_len"] == 20
    sheet = (workdir / "input.csv").read_text().splitlines()
    assert sheet == ["sample,fastq_1,strand",
                     "S1,s3://lab-bucket/comeni/runs/r1/inputs/input/S1/S1_R1.fq.gz,auto"]
    assert sorted(store.objects) == [
        "runs/r1/inputs/fasta/ref.fa", "runs/r1/inputs/input/S1/S1_R1.fq.gz",
        "runs/r1/inputs/reads/S1_R1.fq.gz", "runs/r1/inputs/reads/S1_R2.fq.gz"]
    assert not list(workdir.glob("reads*")), "nothing is linked here: the tasks read the store"


def test_cleaning_deletes_this_runs_uploads_and_work_only():
    store = MemoryStore("s3://lab-bucket/comeni")
    store.objects = {"runs/r1/inputs/a": b"", "runs/r1/work/b": b"", "runs/r10/inputs/c": b""}
    _runner(store).clean(RUN)
    assert list(store.objects) == ["runs/r10/inputs/c"]


def test_the_check_reports_a_missing_or_disabled_queue_and_a_refusal():
    assert _runner().check() == []
    assert "no queue" in _runner(batch=_Batch([])).check()[0].what
    disabled = _runner(batch=_Batch([{"state": "DISABLED", "status": "VALID"}])).check()
    assert "ENABLED and VALID" in disabled[0].what
    refused = _runner(batch=_Batch(refuse="AccessDeniedException")).check()
    assert "AccessDeniedException" in refused[0].what


def test_a_launched_batch_run_leaves_no_secret_in_its_folder(a_run, session, tmp_path,
                                                              monkeypatch):
    """Audit D3: the key reaches Nextflow's environment and nothing on disk."""
    from wiener_api.services import launcher
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    stored = settings.artifact_root / a_run.artifact_id
    (stored / "modules").mkdir(parents=True)
    (stored / "main.nf").write_text("workflow {}\n")
    ref = tmp_path / "ref.fa"
    ref.write_text(">x\nA\n")
    sent(a_run, {"fasta": str(ref)})
    session.commit()
    runner = _runner()
    monkeypatch.setattr(launcher, "runner_for", lambda run, *_: runner)
    seen = {}

    def _spawn(argv, cwd, env=None):
        seen.update(argv=argv, env=env)
        return SimpleNamespace(pid=os.getpid())

    monkeypatch.setattr(launcher, "_spawn", _spawn)
    assert launcher.launch(a_run.id)
    assert seen["env"]["AWS_SECRET_ACCESS_KEY"] == SECRET
    assert seen["argv"][seen["argv"].index("-w") + 1].startswith("s3://lab-bucket/")
    written = [p for p in launcher.work_dir(a_run.id).rglob("*") if p.is_file()]
    assert written, "the run's folder holds its config and params"
    for path in written:
        text = path.read_bytes()
        assert SECRET.encode() not in text and CONFIG["access_key_id"].encode() not in text, path
