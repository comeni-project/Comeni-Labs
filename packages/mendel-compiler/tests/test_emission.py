"""One entry point emits a pipeline's files (audit 4, X16)."""

from comeni_core.artifact.bundle import CONFIG, EMITTED_FILES, WORKFLOW
from mendel_compiler.emission import emitted
from mendel_compiler.emit import emit, emit_config
from mendel_compiler.pipeline_file import load
from support.paths import ROOT


def test_emitted_is_the_pair_in_order():
    pipeline = load(ROOT / "tests/fixtures/saved-pipeline/pipeline.yml")
    files = emitted(pipeline)
    assert tuple(files) == EMITTED_FILES == (WORKFLOW, CONFIG)
    assert files[WORKFLOW] == emit(pipeline) and files[CONFIG] == emit_config(pipeline)
