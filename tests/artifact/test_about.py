"""The `about` block: what the report needs from the registry, recorded in `pipeline.yml`."""

import pytest
import yaml
from comeni_core.artifact.about import About, RegistryNote, about_of, tool_of
from comeni_core.artifact.pipeline import SCHEMA_VERSION, Pipeline
from mendel_resolver import layers as stack_of
from support.paths import ROOT

PIPELINE = ROOT / "tests" / "fixtures" / "pipeline" / "rnaseq-spine.yml"
VERIFIED = RegistryNote(release="v0.9.1", signature="verified")


@pytest.fixture(scope="module")
def stack():
    return stack_of.load(ROOT / "registry")


@pytest.fixture(scope="module")
def pipeline() -> Pipeline:
    return Pipeline.model_validate(yaml.safe_load(PIPELINE.read_text()))


def test_tool_of_is_the_first_two_segments():
    assert tool_of("nf-core/star/align@2.7.11b") == "nf-core/star"


def test_about_lists_each_used_tool_once_sorted(pipeline, stack):
    about = about_of(pipeline, stack.tools, stack.vocabulary, VERIFIED)
    ids = [t.id for t in about.tools]
    assert ids
    assert ids == sorted(set(ids))
    assert set(ids) <= {tool_of(step.module.contract_id) for step in pipeline.steps}
    assert about.registry == VERIFIED
    samtools = [t for t in about.tools if t.id == "nf-core/samtools"]
    assert samtools and samtools[0].cite == "doi:10.1093/bioinformatics/btp352"


def test_the_goal_is_in_words(pipeline, stack):
    about = about_of(pipeline, stack.tools, stack.vocabulary, VERIFIED)
    assert len(about.goal) == len(pipeline.intent.want)
    assert all(word for word in about.goal)
    assert len(about.inputs) == len(pipeline.facts.inputs)


def test_a_pipeline_without_about_has_no_about_key(pipeline):
    assert pipeline.about is None
    assert "about" not in pipeline.model_dump(mode="json")


def test_a_pipeline_with_about_round_trips(pipeline, stack):
    about = about_of(pipeline, stack.tools, stack.vocabulary, VERIFIED)
    kept = pipeline.model_copy(update={"about": about})
    again = Pipeline.model_validate(kept.model_dump(mode="json"))
    assert again.about == about
    assert isinstance(again.about, About)


def test_the_schema_is_version_11():
    assert SCHEMA_VERSION == 11


def test_mendel_build_writes_about_with_no_release(tmp_path):
    from support.pipeline import _build

    out = _build(tmp_path)
    about = yaml.safe_load((out / "pipeline.yml").read_text())["about"]
    assert about["tools"]
    assert about["registry"] == {"signature": "not applicable"}
