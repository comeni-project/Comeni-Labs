"""The saved pipeline: ordering, golden output, and refusal of versions no upgrade reaches.

`make fixtures` (`COMENI_UPDATE_GOLDEN=1`) rewrites the golden files from a build, after a
registry release moves them; review that diff."""

import os

import pytest
import yaml
from comeni_core.artifact.pipeline import Pipeline
from pydantic import ValidationError
from support.paths import ROOT
from support.pipeline import _build

SAVED = ROOT / "tests" / "fixtures" / "saved-pipeline" / "pipeline.yml"
EXAMPLE_NF = ROOT / "tests" / "golden" / "example" / "main.nf"


def test_a_v11_file_puts_intent_and_facts_first(tmp_path):
    out = _build(tmp_path)
    keys = list(yaml.safe_load((out / "pipeline.yml").read_text()))
    assert keys[:3] == ["version", "intent", "facts"]
    assert "goal" not in keys


def _without_checkout(text: str) -> dict:
    """A file without what depends on the registry checkout (layer digests and locators) or
    follows from it (the emitted digests)."""
    document = yaml.safe_load(text)
    document["registry"]["layers"] = [layer["name"] for layer in document["registry"]["layers"]]
    document.pop("emitted")
    return document


def test_the_golden_v11_file_is_what_the_example_builds(tmp_path):
    out = _build(tmp_path)
    if os.environ.get("COMENI_UPDATE_GOLDEN"):
        SAVED.write_text((out / "pipeline.yml").read_text())
    built = _without_checkout((out / "pipeline.yml").read_text())
    assert built == _without_checkout(SAVED.read_text())


def test_the_example_still_emits_what_it_did_before_version_7(tmp_path):
    """Same analysis, byte-identical `.nf` across the change (invariant 10)."""
    out = _build(tmp_path)
    if os.environ.get("COMENI_UPDATE_GOLDEN"):
        EXAMPLE_NF.write_text((out / "main.nf").read_text())
    assert (out / "main.nf").read_text() == EXAMPLE_NF.read_text()


@pytest.mark.parametrize("version", [1, 5, 6, 7, 9])
def test_a_file_older_than_any_release_is_refused_and_told_to_rebuild(version):
    raw = yaml.safe_load(SAVED.read_text())
    raw["version"] = version
    with pytest.raises(ValidationError, match="MD0207.*Rebuild it"):
        Pipeline.model_validate(raw)


def test_a_newer_file_is_refused_and_told_to_upgrade_mendel():
    raw = yaml.safe_load(SAVED.read_text())
    raw["version"] = 12
    with pytest.raises(ValidationError, match="MD0207.*Upgrade Mendel"):
        Pipeline.model_validate(raw)
