"""An analysis's data as a download carries it (2026-12-19).

It starts from `Bindings`, what a run would be sent, so a download holds data only when that data
answers the pipeline. Each file goes under `data/` in the archive and is named by its path there:
no path from this machine is in the result. Nothing is copied here; an entry names the file, which
is read as the download is sent.
"""

import csv
import io
from pathlib import Path
from typing import NamedTuple

from comeni_core.artifact.pipeline import Pipeline
from comeni_core.data.placement import Destination, Placed, deliver, is_cloud, is_file, plan
from comeni_core.zipstream import Entry

from mendel_api.services.data.bindings import Bindings
from mendel_api.services.data.roots import inside_roots

SHEET = "data/samplesheet.csv"


class Carried(NamedTuple):
    """Data an archive carries, or why it cannot."""

    entries: list[Entry] = []
    answers: dict[str, str] = {}
    """Each input it answers, by parameter: a path inside the archive."""
    count: int = 0
    """How many samples, or how many references."""
    refused: str | None = None


class _Refused(Exception):
    pass


class _Archive(Destination):
    """A folder of the download: each file is read as the archive is sent, and named there."""

    def __init__(self, folder: str, roots: list[Path]) -> None:
        self._folder = folder
        self._roots = roots
        self.entries: list[Entry] = []

    def deliver(self, placed: Placed) -> str:
        if is_cloud(placed.file.at):
            raise _Refused("files in cloud storage cannot be included yet")
        try:
            found = inside_roots(placed.file.at, self._roots)
        except ValueError as outside:
            raise _Refused(str(outside)) from None
        if not found.is_file():
            raise _Refused(f"{placed.file.name} is a folder, and only files can be included")
        # A sample's files are in a folder named by its key; a reference's by its input.
        place = placed.to.split("/", 1)[1] if placed.sample is not None else placed.to
        self.entries.append(Entry(f"{self._folder}/{place}", found))
        return self.entries[-1].name


def samples(pipeline: Pipeline | None, bound: Bindings, roots: list[Path]) -> Carried:
    """The samples' files, and the samplesheet that names them."""
    if bound.missing or pipeline is None:
        return _unanswered(pipeline, bound)
    rows = bound.params.get("input")
    if isinstance(rows, dict):
        return Carried(refused="this saved pipeline reads a folder, not a samplesheet: "
                               "rebuild the pipeline to include its samples")
    if not rows:
        return Carried(refused="this pipeline reads no samples")
    try:
        archive, read = _delivered({"input": rows}, bound, "data/samples", roots)
    except _Refused as why:
        return Carried(refused=str(why))
    return Carried([*archive.entries, Entry(SHEET, _csv(read["input"]))], {"input": SHEET},
                   len(rows))


def references(pipeline: Pipeline | None, bound: Bindings, roots: list[Path]) -> Carried:
    """Every input of the whole study: the references, and any lone file that answers one."""
    if bound.missing or pipeline is None:
        return _unanswered(pipeline, bound)
    named = {param: value for param, value in bound.params.items()
             if param != "input" and is_file(value)}
    try:
        archive, answers = _delivered(named, bound, "data/references", roots)
    except _Refused as why:
        return Carried(refused=str(why))
    if not answers:
        return Carried(refused="this pipeline reads no references")
    return Carried(archive.entries, answers, len(archive.entries))


def _delivered(params: dict, bound: Bindings, folder: str,
               roots: list[Path]) -> tuple[_Archive, dict]:
    placement = plan(params, bound.data.files if bound.data is not None else ())
    archive = _Archive(folder, roots)
    return archive, placement.answered(deliver(placement, archive))


def _unanswered(pipeline: Pipeline | None, bound: Bindings) -> Carried:
    """Why nothing can be carried yet. With no kept pipeline, what keeping it needs. Otherwise one
    plain sentence: the samples and the references would each repeat the same list of what is
    missing, and Run already lists it, each with a link to fix it."""
    if pipeline is None:
        return Carried(refused="; ".join(m.why for m in bound.missing))
    return Carried(refused="Not every input is given yet. Run shows what is missing.")


def _csv(rows: list[dict[str, str]]) -> bytes:
    text = io.StringIO()
    out = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return text.getvalue().encode()
