"""The shapes a run's parameter may take besides a plain value: read once, here, into types.

A saved direct pipeline sends its samples as `{"stage": [{"sample", "files"}]}`, which the runner
links into one folder a pattern reads; cloud samples read in place become `{"pattern": …}`. The
route that receives them, placement and the launcher each used to read the dicts by key.
"""

from pydantic import BaseModel, ConfigDict, ValidationError


class StagedSample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sample: str
    files: list[str]


class Staged(BaseModel):
    """Samples whose files the launcher links into the run's own folder (#511)."""

    model_config = ConfigDict(extra="forbid")
    stage: list[StagedSample]


class Pattern(BaseModel):
    """Files Nextflow reads in place by one pattern, given to it as it is."""

    model_config = ConfigDict(extra="forbid")
    pattern: str


def shape_of(value: object) -> Staged | Pattern | None:
    """The shape a parameter's value has, or `None` for a plain value."""
    if not isinstance(value, dict):
        return None
    for shape in (Staged, Pattern):
        try:
            return shape.model_validate(value)
        except ValidationError:
            continue
    return None
