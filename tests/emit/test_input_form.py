"""An artifact distinguishes a direct input glob from a multi-channel samplesheet."""

import subprocess

import pytest
import yaml
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.plan.tiers import Grain, InputForm
from mendel_compiler import pipeline_file
from support.paths import ROOT


@pytest.fixture(scope="module")
def spine(tmp_path_factory) -> Pipeline:
    out = tmp_path_factory.mktemp("input-form")
    subprocess.run(
        ["uv", "run", "mendel", "build", "examples/rnaseq.yml",
         "--registry", "registry", "--out", str(out)],
        check=True, cwd=ROOT, capture_output=True,
    )
    return pipeline_file.load(out / "pipeline.yml")


def test_a_new_build_reads_a_samplesheet(spine):
    """**Every new pipeline with a per-sample input reads a sample sheet** (#650). One
    sample-scoped channel used to be a folder pattern (`fromFilePairs`), which no signed link can
    fill; a CSV cell holds any file Nextflow reads. `DIRECT` stays a form a saved file may name,
    and `packages/mendel-compiler/tests/test_emit.py`'s spine golden pins that it emits as before.
    """
    from mendel_compiler.emit import emit

    per_sample = [c.name for c in spine.channels if c.grain is Grain.SAMPLE]
    assert per_sample == ["reads"], f"the spine's sample-scoped channels moved: {per_sample}"
    assert spine.input_form is InputForm.SAMPLESHEET
    workflow = emit(spine)
    assert "splitCsv" in workflow
    assert "fromFilePairs" not in workflow


def test_a_single_end_sheet_reads_one_file_per_row(spine):
    """A one-file sample (single-end reads) is one column: its row's file, and no second."""
    from mendel_compiler.emit import emit

    doc = yaml.safe_load(spine.model_dump_json())
    reads = next(c for c in doc["channels"] if c["name"] == "reads")
    reads["columns"] = reads["columns"][:1]
    workflow = emit(Pipeline.model_validate(doc))
    assert workflow.count("file(row.") == 1


def test_it_is_derived_and_not_authored(spine):
    """Two sample-scoped channels is a table; one is a glob. Nobody types this."""
    doc = yaml.safe_load(spine.model_dump_json())
    doc["channels"][0]["grain"] = "sample"
    doc["channels"][1]["grain"] = "sample"
    doc["input_form"] = "samplesheet"
    # Two sample-scoped channels *and* a samplesheet is the consistent pair, so this loads —
    # which is the check that the refusal below is about disagreement and not about counting.
    assert Pipeline.model_validate(doc).input_form is InputForm.SAMPLESHEET


def test_a_samplesheet_with_no_sample_channel_is_refused(spine):
    """MD0229. A sheet's columns are its per-sample channels; with none, Wiener would ask for a
    CSV that has no reason to exist. One channel is a sheet now (#650)."""
    doc = yaml.safe_load(spine.model_dump_json())
    for channel in doc["channels"]:
        channel["grain"] = "study"
    with pytest.raises(ValueError, match="MD0229"):
        Pipeline.model_validate(doc)


def test_two_channels_reading_one_parameter_are_refused(spine):
    """**What *claimed twice* actually means.** A laboratory supplies one path and both
    channels silently read it, which is the merge this plan exists to remove."""
    doc = yaml.safe_load(spine.model_dump_json())
    doc["channels"][1]["param"] = doc["channels"][0]["param"]
    with pytest.raises(ValueError, match="MD0229"):
        Pipeline.model_validate(doc)


def test_three_sample_channels_with_their_own_parameters_load_as_direct():
    """**The arm the plan asked for would have refused this spine.**

    §5.2 asks MD0229 to refuse *a non-samplesheet form with more than one sample-scoped
    channel*. The spine has three channels with three parameters, all sample-scoped — that arm
    refuses it, and `mendel emit` stops being able to read the pipeline it exists for.

    Sharing a *scope* is not claiming a parameter twice. This is the fixture that says so.
    """
    spine = ROOT / "tests" / "fixtures" / "pipeline" / "rnaseq-spine.yml"
    loaded = Pipeline.model_validate(yaml.safe_load(spine.read_text()))
    assert loaded.input_form is InputForm.DIRECT
    assert len({c.param for c in loaded.channels}) == len(loaded.channels)


def test_the_words_are_generated_rather_than_authored():
    """The spec asked for prose in the artifact and that would have been a fifteenth free-text
    field. The choice is an enum; a reader's sentence is built from it and the channel names.

    Checked against the *schema*, because an optional prose field that happens to be empty in
    one fixture is exactly the shape that starts holding data later without anybody deciding.
    """
    schema = Pipeline.model_json_schema()
    field = schema["properties"]["input_form"]
    assert "$ref" in str(field) or "enum" in str(field), (
        "input_form is not a closed choice — a string here is how a boundary widens"
    )
    assert [c.value for c in InputForm] == ["direct", "samplesheet"]
