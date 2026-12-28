"""Saved pipelines from earlier releases are upgraded, one step per schema version (audit 5)."""

import re

import pytest
import yaml
from comeni_core.artifact.pipeline import SCHEMA_VERSION, Pipeline
from comeni_core.artifact.upgrade import UPGRADES, upgraded
from support.paths import ROOT

OLD = ROOT / "tests/fixtures/old-pipelines"


def _v10() -> dict:
    """Written by Comeni 0.0.3 (`git show v0.0.3:tests/fixtures/pipeline-v10/pipeline.yml`)."""
    return yaml.safe_load((OLD / "v10.yml").read_text())


def test_a_version_ten_file_reads_as_the_current_version():
    pipeline = Pipeline.model_validate(_v10())
    assert pipeline.version == SCHEMA_VERSION
    assert pipeline.about is None


def test_upgrading_ten_loses_nothing_but_the_number():
    data, was = upgraded(_v10())
    assert was == 10
    before = _v10()
    assert {k: v for k, v in data.items() if k != "version"} == {
        k: v for k, v in before.items() if k != "version"}
    assert data["emitted"]["schema_version"] == 10, "the digests were taken under 10"


def test_a_current_file_is_left_alone():
    data = {"version": SCHEMA_VERSION, "x": 1}
    assert upgraded(data) == (data, None)


def test_a_version_nine_file_is_still_refused_with_rebuild():
    with pytest.raises(ValueError, match="MD0207.*Rebuild it"):
        Pipeline.model_validate({**_v10(), "version": 9})


def test_a_newer_file_is_refused_with_upgrade_mendel():
    with pytest.raises(ValueError, match="MD0207.*Upgrade Mendel"):
        Pipeline.model_validate({**_v10(), "version": SCHEMA_VERSION + 1})


def test_the_chain_reaches_the_current_version():
    """A schema bump without its step fails here, and so does a fixture of the old version."""
    assert [step.source for step in UPGRADES] == list(range(10, SCHEMA_VERSION))
    assert all((OLD / f"v{step.source}.yml").exists() for step in UPGRADES)


def test_a_pipeline_with_a_fact_decision_goes_through_stale_reasons():
    """The app writes fact decisions (#338); `stale_reasons` read `human_override` on each and
    raised AttributeError, so emit, publish and upgrade crashed (audit 5)."""
    from comeni_core.plan.decision import FactDecision
    from mendel_compiler.pipeline_file import stale_reasons

    pipeline = Pipeline.model_validate(_v10())
    fact = FactDecision(key="star.strandedness", subject="strandedness", reason="r",
                        resolved_by="flag-only", unknown=["strandedness"])
    with_fact = pipeline.model_copy(update={"decisions": [*pipeline.decisions, fact]})
    assert isinstance(stale_reasons(with_fact), list)


def test_no_fixture_is_named_for_a_schema_version():
    """A schema bump renamed `pipeline-vNN` and every path to it, about forty files. Old files
    upgrade now, so the saved pipeline's fixture has a name that does not move (audit 5)."""
    names = [p.name for p in (ROOT / "tests/fixtures").iterdir()]
    assert "saved-pipeline" in names
    assert not [n for n in names if re.fullmatch(r"pipeline-v\d+", n)]


def test_an_upgraded_file_is_not_taken_for_a_hand_edit():
    """Its `from_digest` was taken under version 10; compared with a version-11 digest it read
    as changed since the Nextflow was generated, and publish and upgrade refused it, blaming the
    person (review of audit 5)."""
    from mendel_compiler.pipeline_file import is_stale

    assert is_stale(Pipeline.model_validate(_v10())) is False
