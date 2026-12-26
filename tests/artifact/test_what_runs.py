"""*Does it run the same?* is answered by the bytes that run (audit 3, 2026-12-20)."""

import json

import pytest
from comeni_core.artifact.bundle import Bundle
from comeni_core.artifact.pipeline import Pipeline
from mendel_api.services import blueprint
from mendel_compiler import pipeline_file
from mendel_compiler.emit import emit, emit_config
from support.contracts import _leaves, _others, _with
from support.goals import GOALS


@pytest.fixture(scope="module")
def pipeline() -> Pipeline:
    made, _ = blueprint.resolve(GOALS["read length varies"])
    return made.pipeline


def _bundle(pipeline: Pipeline) -> Bundle:
    return Bundle.of([("main.nf", emit(pipeline).encode()),
                      ("nextflow.config", emit_config(pipeline).encode())])


def _altered(pipeline: Pipeline):
    """The pipeline with each field changed in turn, where that is still a pipeline."""
    document = pipeline.model_dump(mode="json")
    for path, value in _leaves(document):
        for other in _others(value, ["bai", "forward", "gtf"]):
            try:
                found = Pipeline.model_validate(_with(document, path, other))
                bundle = _bundle(found)
            except Exception:  # noqa: BLE001 — not a pipeline, or not one that can be emitted
                continue
            if found != pipeline:
                yield ".".join(map(str, path)), found, bundle
                break


def test_every_change_that_runs_differently_is_seen(pipeline):
    """Opening a file said *no differences* for 51 of these."""
    runs = _bundle(pipeline)
    differently, same, silent = 0, 0, []
    for where, found, bundle in _altered(pipeline):
        if bundle.identity == runs.identity:
            same += 1
            continue
        differently += 1
        if not pipeline_file.differences(pipeline, found):
            silent.append(where)
    assert silent == []
    assert differently > 60 and same > 60


def test_a_reason_or_a_review_is_the_same_pipeline_to_run(pipeline):
    step = pipeline.steps[0]
    said = step.model_copy(update={"why": step.why.model_copy(update={"reason": "other words"})})
    changed = pipeline.model_copy(update={"steps": [said, *pipeline.steps[1:]]})
    assert changed.content_digest() != pipeline.content_digest()
    assert _bundle(changed).identity == _bundle(pipeline).identity
    assert pipeline_file.differences(pipeline, changed) == []


def test_the_saved_file_names_what_runs(pipeline, tmp_path):
    (tmp_path / "main.nf").write_text(emit(pipeline))
    (tmp_path / "nextflow.config").write_text(emit_config(pipeline))
    code = tmp_path / "modules/nf-core/star/align"
    code.mkdir(parents=True)
    (code / "main.nf").write_text("process STAR_ALIGN {}")
    stamped = pipeline_file.stamp(tmp_path, pipeline)
    assert stamped.emitted.runs == Bundle.in_directory(tmp_path).identity
    assert json.loads(stamped.model_dump_json())["emitted"]["runs"].startswith("run:sha256:")
    (code / "main.nf").write_text("process STAR_ALIGN { something else }")
    assert stamped.emitted.runs != Bundle.in_directory(tmp_path).identity
