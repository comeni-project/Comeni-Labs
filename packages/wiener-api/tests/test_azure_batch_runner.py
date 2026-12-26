"""Azure Batch as a Runner (#618): the same template as AWS, with Azure's executor, keys and pool
cleanup. No Azure: a MemoryStore and a stand-in Batch client."""

import os
from types import SimpleNamespace

import pytest
from azure.core.exceptions import ClientAuthenticationError, HttpResponseError, ServiceRequestError
from pydantic import ValidationError
from wiener_api import runners
from wiener_api.runners.azure import AzureBatchConfig, AzureBatchRunner
from wiener_api.runners.store import MemoryStore
from wiener_files import sent

BATCH_KEY = "YmF0Y2gta2V5LXRoYXQtaXMtc2VjcmV0LWFuZC1sb25nLWVub3VnaA=="
STORAGE_KEY = "c3RvcmFnZS1rZXktdGhhdC1pcy1zZWNyZXQtYW5kLWxvbmctZW5vdWdo"
CONFIG = dict(name="lab-azure", location="westeurope", batch_account="labbatch",
              batch_account_key=BATCH_KEY, storage_account="labstore",
              storage_account_key=STORAGE_KEY, container="comeni-runs")
RUN = SimpleNamespace(id="r1")


class _Batch:
    def __init__(self, raises=None):
        self.raises = raises

    def list_pools(self):
        if self.raises:
            raise self.raises
        return iter([])


def _runner(store=None, batch=None, **over):
    return AzureBatchRunner(AzureBatchConfig(**{**CONFIG, **over}),
                            store=store or MemoryStore("az://comeni-runs/comeni"),
                            batch_client=batch or _Batch())


def test_the_executor_is_named_in_site_config_with_pools_deleted_and_no_key():
    runner = _runner()
    text = runner.site_config(RUN)
    assert "process.executor = 'azurebatch'" in text and "location = 'westeurope'" in text
    assert "deletePoolsOnCompletion = true" in text and "deleteJobsOnCompletion = true" in text
    assert BATCH_KEY not in text and STORAGE_KEY not in text
    assert runner.profile is None
    assert runner.environment() == {
        "AZURE_BATCH_ACCOUNT_NAME": "labbatch", "AZURE_BATCH_ACCOUNT_KEY": BATCH_KEY,
        "AZURE_STORAGE_ACCOUNT_NAME": "labstore", "AZURE_STORAGE_ACCOUNT_KEY": STORAGE_KEY}
    assert runner.work_uri(RUN, None) == "az://comeni-runs/comeni/runs/r1/work"
    assert not runner.console_shell


@pytest.mark.parametrize("field,value", [
    ("location", "west europe'"), ("batch_account", "Lab_Batch"), ("container", "ab"),
    ("container", "comeni--runs"), ("storage_account", "x" * 25), ("prefix", ""),
])
def test_a_value_that_could_become_groovy_or_break_azure_is_refused(field, value):
    with pytest.raises(ValidationError):
        AzureBatchConfig(**{**CONFIG, field: value})


def test_the_check_says_why_the_account_does_not_answer():
    assert _runner().check() == []
    refused = _runner(batch=_Batch(ClientAuthenticationError("no"))).check()
    assert "refused the key" in refused[0].what
    answered = HttpResponseError("forbidden")
    answered.status_code = 403
    assert "403" in _runner(batch=_Batch(answered)).check()[0].what
    away = _runner(batch=_Batch(ServiceRequestError("dns"))).check()
    assert "could not be reached" in away[0].what


def test_an_azure_record_becomes_its_runner_through_the_same_registry():
    from pydantic import SecretStr

    record = {**CONFIG, "kind": "azurebatch", "label": "Lab Azure",
              "batch_account_key": SecretStr(BATCH_KEY),
              "storage_account_key": SecretStr(STORAGE_KEY),
              "region": "", "queue": None}
    built = runners.configured([record])
    azure = built.runners["lab-azure"]
    assert isinstance(azure, AzureBatchRunner) and built.problems == {}
    assert azure.store.uri("x") == "az://comeni-runs/comeni/x"
    assert runners.runner_class("azurebatch") is AzureBatchRunner


def test_a_launched_azure_run_names_only_the_container_profile_and_leaves_no_key(
        a_run, session, tmp_path, monkeypatch):
    from wiener_api.services import launcher
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    ref = tmp_path / "ref.fa"
    ref.write_text(">x\nA\n")
    sent(a_run, {"fasta": str(ref)})
    session.commit()
    runner = _runner()
    monkeypatch.setattr(launcher, "runner_for", lambda run, *_: runner)
    seen = {}
    monkeypatch.setattr(launcher, "_spawn", lambda argv, cwd, env=None: seen.update(
        argv=argv, env=env) or SimpleNamespace(pid=os.getpid()))
    assert launcher.launch(a_run.id)
    argv = seen["argv"]
    assert argv[argv.index("-profile") + 1] == settings.container_profile
    assert argv[argv.index("-w") + 1] == f"az://comeni-runs/comeni/runs/{a_run.id}/work"
    assert seen["env"]["AZURE_BATCH_ACCOUNT_KEY"] == BATCH_KEY
    for path in [p for p in launcher.work_dir(a_run.id).rglob("*") if p.is_file()]:
        text = path.read_bytes()
        assert BATCH_KEY.encode() not in text and STORAGE_KEY.encode() not in text, path
