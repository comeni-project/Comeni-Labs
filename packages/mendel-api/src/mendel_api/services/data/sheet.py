"""A sample sheet joined to the samples table as columns (#515). Pure: text in, columns out.

A lab's sheet of conditions and batches becomes the same `{column: {sample: value}}` a person
types with *+ Add column*, so the run's samplesheet reads it the same way. Every name the sheet
cannot place is reported rather than dropped quietly: a row that matches no sample, a sample with
no row, a column skipped and why.
"""

import csv
import io
from collections.abc import Iterable, Mapping

from comeni_core.diagnostics import coded
from pydantic import BaseModel

LIMIT = 1024 * 1024
"""The largest sheet read, in characters: far above any lab's sheet."""

NAME_HEADERS = ("sample", "sample_id", "sample_name", "name", "id")
"""Headers read as the sample names, in this order of preference, ignoring case and spaces."""


class NotASheet(ValueError):
    """The text has no header and rows to read."""


class NoneMatched(ValueError):
    """Not one row names a sample of this analysis (`MI0229`)."""


class Skipped(BaseModel):
    column: str
    reason: str


class SheetReport(BaseModel):
    """What the sheet joined, and everything it could not place."""

    sample_column: str
    matched: int
    joined: list[str] = []
    unmatched: list[str] = []
    """Names in the sheet that match no sample, sorted."""
    missing: list[str] = []
    """Samples with no row in the sheet, sorted."""
    ambiguous: list[str] = []
    """Names that match two samples by case alone, so are not joined, sorted."""
    skipped: list[Skipped] = []


class Joined(BaseModel):
    columns: dict[str, dict[str, str]]
    """Every column after the join: the existing ones, with the sheet's merged in."""
    report: SheetReport


def _rows(text: str) -> list[list[str]]:
    if len(text) > LIMIT:
        raise NotASheet(f"this sheet is larger than {LIMIT // 1024} KiB")
    text = text.removeprefix("﻿")
    header = text.split("\n", 1)[0]
    rows = [row for row in csv.reader(io.StringIO(text), delimiter="\t" if "\t" in header else ",")
            if any(cell.strip() for cell in row)]
    if len(rows) < 2 or len(rows[0]) < 2:
        raise NotASheet("a sample sheet needs a header row, a column of sample names, at least "
                        "one other column, and at least one row")
    return rows


def _name_column(header: list[str]) -> int:
    folded = [h.strip().lower().replace(" ", "_") for h in header]
    for wanted in NAME_HEADERS:
        if wanted in folded:
            return folded.index(wanted)
    return 0


def _matcher(samples: Iterable[str]):
    exact = set(samples)
    folded: dict[str, list[str]] = {}
    for name in exact:
        folded.setdefault(name.casefold(), []).append(name)

    def match(name: str) -> tuple[str | None, bool]:
        """The sample this name means, and whether it is ambiguous."""
        if name in exact:
            return name, False
        found = folded.get(name.casefold(), [])
        return (found[0], False) if len(found) == 1 else (None, len(found) > 1)
    return match


def join(text: str, *, samples: Iterable[str], measured: set[str],
         columns: Mapping[str, Mapping[str, str]]) -> Joined:
    samples = list(samples)
    rows = _rows(text)
    header = [h.strip() for h in rows[0]]
    key = _name_column(header)
    match = _matcher(samples)

    placed: dict[str, list[str]] = {}
    unmatched: set[str] = set()
    ambiguous: set[str] = set()
    for row in rows[1:]:
        name = row[key].strip() if key < len(row) else ""
        if not name:
            continue
        sample, tied = match(name)
        if sample is None:
            (ambiguous if tied else unmatched).add(name)
            continue
        placed[sample] = row
    if not placed:
        raise NoneMatched(coded("MI0229", f"no name in the column {header[key]!r} is a sample of "
                                          "this analysis"))

    merged = {name: dict(values) for name, values in columns.items()}
    joined: list[str] = []
    skipped: list[Skipped] = []
    seen: set[str] = set()
    for index, name in enumerate(header):
        if index == key or not name:
            continue
        if name in measured:
            skipped.append(Skipped(column=name, reason="measured on this data already"))
            continue
        if name in seen:
            skipped.append(Skipped(column=name, reason="repeated: the first one is used"))
            continue
        seen.add(name)
        values = {sample: row[index].strip() for sample, row in placed.items()
                  if index < len(row) and row[index].strip()}
        if not values:
            skipped.append(Skipped(column=name, reason="no value for any matched sample"))
            continue
        merged[name] = {**merged.get(name, {}), **values}
        joined.append(name)

    return Joined(columns=merged, report=SheetReport(
        sample_column=header[key], matched=len(placed), joined=joined,
        unmatched=sorted(unmatched), missing=sorted(set(samples) - placed.keys()),
        ambiguous=sorted(ambiguous), skipped=skipped))
