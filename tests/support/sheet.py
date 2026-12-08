"""A sample sheet for a built pipeline, as Wiener writes one (#650): every pipeline with a
per-sample input reads `params.input` as a CSV, so a test that runs one hands it rows rather
than a folder pattern. Columns come from the saved `pipeline.yml`, never typed here."""

from __future__ import annotations

import csv
import pathlib

from comeni_core import yaml_strict
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.plan.tiers import Grain


def write_sheet(built: pathlib.Path, rows: dict[str, list[pathlib.Path]],
                to: pathlib.Path) -> pathlib.Path:
    """`rows` is each sample's files, in the per-sample channel's column order."""
    pipeline = Pipeline.model_validate(yaml_strict.load(built / "pipeline.yml"))
    (channel,) = [c for c in pipeline.channels if c.grain is Grain.SAMPLE and c.table is None]
    assert rows, "a sheet needs at least one sample"
    with to.open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["sample", *channel.columns])
        for sample, files in rows.items():
            writer.writerow([sample, *map(str, files)])
    return to
