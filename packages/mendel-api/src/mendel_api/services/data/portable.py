"""An analysis's data as a download carries it (2026-12-19).

It starts from `Bindings`, what a run would be sent, so a download holds data only when that data
answers the pipeline. Each file goes under `data/` in the archive and is named by its path there:
no path from this machine is in the result. Nothing is copied here; an entry names the file, which
is read as the download is sent.
"""

import csv
import io
import os
from pathlib import Path
from typing import NamedTuple

from comeni_core.artifact.pipeline import Pipeline
from comeni_core.zipstream import Entry

from mendel_api.services.data.bindings import SAMPLE, Bindings
from mendel_api.services.data.files import is_cloud
from mendel_api.services.data.roots import inside_roots

SHEET = "data/samplesheet.csv"


class Placed(NamedTuple):
    """Data placed in an archive, or why it cannot be."""

    entries: list[Entry] = []
    answers: dict[str, str] = {}
    """Each input it answers, by parameter: a path inside the archive."""
    count: int = 0
    """How many samples, or how many references."""
    refused: str | None = None


class _Refused(Exception):
    pass


class _Folder:
    """One folder of the archive: each file once, and no two under one name."""

    def __init__(self, name: str, roots: list[Path]) -> None:
        self._name = name
        self._roots = roots
        self._at: dict[Path, str] = {}

    def place(self, path: str, owner: str) -> str:
        """Where `path` goes. `owner` tells it apart from another file of the same name."""
        if is_cloud(path):
            raise _Refused("files in cloud storage cannot be included yet")
        try:
            found = inside_roots(path, self._roots)
        except ValueError as outside:
            raise _Refused(str(outside)) from None
        if not found.is_file():
            raise _Refused(f"{os.path.basename(path)} is a folder, and only files can be included")
        if found not in self._at:
            self._at[found] = f"{self._name}/{self._free(os.path.basename(path), owner)}"
        return self._at[found]

    def _free(self, name: str, owner: str) -> str:
        # Ignoring case: macOS and Windows would unpack one of the two over the other.
        taken = {at.rsplit("/", 1)[1].lower() for at in self._at.values()}
        owned = f"{owner.replace('/', '_')}_{name}"
        tries = [name, owned, *(f"{n}_{owned}" for n in range(2, len(taken) + 3))]
        return next(t for t in tries if t.lower() not in taken)

    @property
    def entries(self) -> list[Entry]:
        return [Entry(at, found) for found, at in self._at.items()]


def samples(pipeline: Pipeline | None, bound: Bindings, roots: list[Path]) -> Placed:
    """The samples' files, and the samplesheet that names them."""
    if bound.missing or pipeline is None:
        return _unanswered(bound)
    rows = bound.params.get("input")
    if isinstance(rows, dict):
        return Placed(refused="this saved pipeline reads a folder, not a samplesheet: "
                              "rebuild the pipeline to include its samples")
    if not rows:
        return Placed(refused="this pipeline reads no samples")
    files = {column for channel in pipeline.channels
             if channel.grain.value == "sample" and channel.table is None
             for column in channel.columns}
    folder = _Folder("data/samples", roots)
    try:
        placed = [{column: folder.place(cell, row[SAMPLE]) if column in files and cell else cell
                   for column, cell in row.items()} for row in rows]
    except _Refused as why:
        return Placed(refused=str(why))
    return Placed([*folder.entries, Entry(SHEET, _csv(placed))], {"input": SHEET}, len(rows))


def references(pipeline: Pipeline | None, bound: Bindings, roots: list[Path]) -> Placed:
    """Every input of the whole study: the references, and any lone file that answers one."""
    if bound.missing or pipeline is None:
        return _unanswered(bound)
    folder = _Folder("data/references", roots)
    try:
        answers = {param: folder.place(value, param) for param, value in bound.params.items()
                   if param != "input" and isinstance(value, str) and value}
    except _Refused as why:
        return Placed(refused=str(why))
    if not answers:
        return Placed(refused="this pipeline reads no references")
    return Placed(folder.entries, answers, len(folder.entries))


def _unanswered(bound: Bindings) -> Placed:
    return Placed(refused="; ".join(m.why for m in bound.missing))


def _csv(rows: list[dict[str, str]]) -> bytes:
    text = io.StringIO()
    out = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    out.writeheader()
    out.writerows(rows)
    return text.getvalue().encode()
