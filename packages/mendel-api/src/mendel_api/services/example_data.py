"""The example's test data (onboarding, Run the example): a pinned standard set, declared in
`examples/rnaseq-test-data.yml` beside the example pipeline, with the run time measured on it."""

from pathlib import Path

from comeni_core import yaml_strict
from comeni_core.declared.vocabulary import StandardSet
from pydantic import BaseModel

MANIFEST = Path(__file__).resolve().parents[5] / "examples" / "rnaseq-test-data.yml"
"""Beside the example pipeline: at the repository root, and at `/app` in the image."""


class ExampleData(BaseModel):
    set: StandardSet
    measured_minutes: int
    """How long a run of the example took where it was measured, rounded up."""
    measured_on: str
    """What it was measured on, in a person's words."""


def load() -> ExampleData:
    raw = yaml_strict.load(MANIFEST)
    return ExampleData(
        set=StandardSet(set=raw["set"], label=raw["label"], files=raw["files"]),
        measured_minutes=raw["measured_minutes"],
        measured_on=raw["measured_on"],
    )
