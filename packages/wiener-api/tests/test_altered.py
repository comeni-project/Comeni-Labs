"""What runs is what was saved (audit 3, 2026-12-20): altered tool code used to run under the name
of the pipeline that had been reviewed."""

import io
import zipfile

import pytest
from comeni_core import yaml_strict
from comeni_core.artifact.bundle import Bundle
from comeni_core.artifact.emitted import Emitted
from comeni_core.artifact.pipeline import Pipeline
from wiener_api.models import Run, RunArtifact
from wiener_api.services import launcher
from wiener_api.settings import settings
from wiener_files import PIPELINE

CODE = "modules/nf-core/star/align/main.nf"
RUNS = {"main.nf": "workflow {}\n", "nextflow.config": "params {\n    input = null\n}\n",
        CODE: "process STAR_ALIGN { as reviewed }"}


def _zip(**changed) -> bytes:
    """A saved pipeline that names what it runs, with some of it changed afterwards."""
    import yaml

    said = Bundle.of((name, text.encode()) for name, text in RUNS.items()).identity
    pipeline = Pipeline.model_validate(yaml_strict.load(PIPELINE)).model_copy(
        update={"emitted": Emitted(runs=said)})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("pipeline.yml", yaml.safe_dump(pipeline.model_dump(mode="json")))
        for name, text in {**RUNS, **changed}.items():
            archive.writestr(name, text)
    return buffer.getvalue()


def _send(client, data: bytes):
    return client.post("/api/artifacts", files={"bundle": ("p.zip", data)})


def test_a_pipeline_as_it_was_saved_is_taken(client):
    assert _send(client, _zip()).status_code == 201


@pytest.mark.parametrize("name", RUNS)
def test_a_changed_file_is_refused_when_it_arrives(client, session, name):
    answer = _send(client, _zip(**{name: RUNS[name] + "// changed"}))
    assert answer.status_code == 422 and "MW0109" in answer.json()["detail"]
    assert session.query(RunArtifact).count() == 0



def test_a_refused_upload_leaves_nothing_on_disk(client):
    """It was unpacked before it was checked, and the unpacked copy stayed (branch review)."""
    from wiener_api.settings import settings

    name = next(iter(RUNS))
    assert _send(client, _zip(**{name: RUNS[name] + "// changed"})).status_code == 422
    root = settings.artifact_root
    assert not root.exists() or list(root.iterdir()) == []


def test_an_added_file_of_code_is_refused(client):
    assert _send(client, _zip(**{"modules/extra/main.nf": "process EXTRA {}"})).status_code == 422


def test_a_report_beside_it_changes_nothing(client):
    assert _send(client, _zip(**{"report.html": "other words"})).status_code == 201


def test_a_file_changed_after_it_arrived_does_not_run(client, session, monkeypatch):
    stored = _send(client, _zip()).json()["artifact_id"]
    run_id = client.post("/api/runs", json={"artifact_id": stored,
                                            "params": {"input": "x"}}).json()["run_id"]
    (settings.artifact_root / stored / CODE).write_text("process STAR_ALIGN { something else }")

    def never(*args, **kwargs):
        raise AssertionError("it was started")

    monkeypatch.setattr(launcher, "_spawn", never)
    assert launcher.launch(run_id) is False
    session.expire_all()
    assert session.get(Run, run_id).phase == "failed"
