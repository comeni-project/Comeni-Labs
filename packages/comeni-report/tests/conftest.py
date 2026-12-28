"""The report's fixtures: the example pipeline as `mendel build` writes it, `about` included."""

import pytest
import yaml
from comeni_core.artifact.pipeline import Pipeline
from support.paths import ROOT

EXAMPLE = ROOT / "tests" / "fixtures" / "saved-pipeline" / "pipeline.yml"


@pytest.fixture(scope="session")
def example_text() -> str:
    return EXAMPLE.read_text()


@pytest.fixture(scope="session")
def example(example_text) -> Pipeline:
    return Pipeline.model_validate(yaml.safe_load(example_text))
