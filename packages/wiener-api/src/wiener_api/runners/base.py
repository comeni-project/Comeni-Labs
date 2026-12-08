"""Where a run executes: one `Runner` per place (#618).

**The launcher owns what is the same everywhere**: claiming the run, copying the artifact,
reporting to the ingest app, `--outdir`, the terminal Nextflow draws into and the pid that
cancels it. **A runner owns what differs by place**: the executor profile, where the work
directory is, the site facts it adds to `site.config`, the credentials Nextflow needs, how the
inputs reach the tasks, and what to delete afterwards. Nothing else in Wiener branches on a
runner's kind.

Staging is a template method. `stage` walks a run's parameters the same way for every runner,
writes a samplesheet into the run's folder, and asks two hooks where each file goes:
`place_sample` for a sample's file staged under a name of its own, `place_file` for any other.
A runner on this machine links or keeps the path; a batch runner uploads the file. Only the
files the parameters name are staged, never their folders (safety audit D1).
"""

import csv
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from wiener_api.models import Run

CLOUD = ("s3://", "az://")
"""The cloud objects a run may name, inside a configured source (#516)."""


@dataclass(frozen=True)
class Problem:
    """Something that stops this runner from launching, as a person reads it."""

    what: str


def _suffix(path: str) -> str:
    name = os.path.basename(path)
    return name[name.index("."):] if "." in name else ""


class Runner(ABC):
    """A place a run executes. Subclasses say what differs; the template does the rest."""

    kind: ClassVar[str]
    """The kind of place (`local`, `awsbatch`), which is also the executor profile's name."""
    console_shell: ClassVar[bool] = False
    """Whether Run → Console may open a shell beside the run (audit D6: only on this machine)."""

    def __init__(self, name: str, label: str):
        self.name = name
        self.label = label
        self._sources = None

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"

    # ---- what the head process is told ------------------------------------------------------

    @property
    def profile(self) -> str | None:
        """The executor profile the emitted `nextflow.config` declares for this place, or `None`
        when the runner names its executor in `site.config` instead. The emitted profiles are a
        fixed set (`local`, `k8s`, `awsbatch`) inside every kept pipeline's recorded digests, so a
        new kind of place does not add one."""
        return self.kind

    @abstractmethod
    def work_uri(self, run: Run, workdir: Path) -> str:
        """Nextflow's work directory (`-w`) for this run."""

    def site_config(self, run: Run) -> str:
        """Lines for `site.config` that only this place knows. **Never a secret**: the file
        stays in the run's folder, and Run → Console can show it."""
        return ""

    def ingest_url(self, run: Run, base: str) -> str:
        """Where the head process posts its events. Here for every runner whose head runs here;
        a runner whose head runs elsewhere answers with its tunnel's end."""
        return base

    def wrap(self, argv: list[str], run: Run, workdir: Path) -> list[str]:
        """What to spawn in place of Nextflow's `argv`. Nextflow itself, unless the head runs
        elsewhere: then the session that takes it there."""
        return argv

    def environment(self) -> dict[str, str]:
        """Variables only the Nextflow process gets: where a runner's credentials go, so that
        none is written to a file (audit D3)."""
        return {}

    # ---- the inputs ---------------------------------------------------------------------------

    @abstractmethod
    def place_file(self, run: Run, path: str, key: str) -> str:
        """Where the tasks read `path`, a file the parameters name. `key` is the name it may be
        given under the run (`<param>/<file>`)."""

    @abstractmethod
    def place_sample(self, run: Run, path: str, key: str, workdir: Path) -> None:
        """Put one sample's file at `key` under the run's sample folder, under its new name."""

    @abstractmethod
    def sample_folder(self, run: Run, name: str, workdir: Path) -> str:
        """Where the files `place_sample` put for parameter `name` are read from."""

    def stage(self, run: Run, params: dict[str, object], workdir: Path,
              sources=None) -> dict[str, object]:
        """Each parameter as the tasks read it: samples placed under their names, a samplesheet
        written as a CSV in the run's folder with its file cells placed, a path placed, a cloud
        object as `cloud_input` gives it (`sources` says whose it is), and a saved direct
        pipeline's cloud pattern (`{"pattern": …}`) as it is. Anything else passes through. The
        paths and URIs were checked before this."""
        self._sources = sources
        written: dict[str, object] = {}
        for name, value in params.items():
            if isinstance(value, dict) and isinstance(value.get("stage"), list):
                written[name] = self._stage_samples(run, name, value["stage"], workdir)
            elif isinstance(value, dict) and isinstance(value.get("pattern"), str):
                written[name] = value["pattern"]
            elif isinstance(value, list) and value and all(isinstance(r, dict) for r in value):
                written[name] = self._samplesheet(run, name, value, workdir)
            else:
                written[name] = self._cell(run, name, value)
        return written

    def _stage_samples(self, run: Run, name: str, samples: list[dict], workdir: Path) -> str:
        """Each sample's files under its own name, read 1 and read 2 as `_R1`/`_R2`, and the
        parameter a pattern over that folder, so Nextflow reads exactly these files."""
        paired = any(len(s["files"]) == 2 for s in samples)
        for sample in samples:
            stem = str(sample["sample"]).replace(os.sep, "_")
            files = list(sample["files"])
            names = ([f"{stem}_R{i}{_suffix(f)}" for i, f in enumerate(files, 1)]
                     if len(files) == 2 else [f"{stem}{_suffix(files[0])}"])
            for link, target in zip(names, files, strict=True):
                self.place_sample(run, target, f"{name}/{link}", workdir)
        folder = self.sample_folder(run, name, workdir)
        return f"{folder}/*_R{{1,2}}.*" if paired else f"{folder}/*"

    def _samplesheet(self, run: Run, name: str, rows: list[dict], workdir: Path) -> str:
        """A samplesheet as a CSV in the run's own folder, never in a table (invariant 15): its
        file cells placed, every row's columns in first-seen order so a short first row drops
        none, and quoted where a cell needs it."""
        columns = list(dict.fromkeys(column for row in rows for column in row))
        placed = [{column: self._cell(run, name, row.get(column, "")) for column in columns}
                  for row in rows]
        path = workdir / f"{name}.csv"
        with path.open("w", newline="") as sheet:
            out = csv.writer(sheet, lineterminator="\n")
            out.writerow(columns)
            out.writerows([str(row[column]) for column in columns] for row in placed)
        return str(path)

    def _cell(self, run: Run, name: str, value: object) -> object:
        if isinstance(value, str) and value.startswith("/"):
            return self.place_file(run, value, f"{name}/{os.path.basename(value)}")
        if isinstance(value, str) and value.startswith(CLOUD):
            source = self._sources.owner(value) if self._sources is not None else None
            if source is None:
                raise ValueError(f"{value} is in no cloud data source")
            return self.cloud_input(source, value)
        return value

    def summary(self) -> str:
        """One line a person reads under the runner's name: where, and on what."""
        return ""

    def reads_in_place(self, path: str) -> bool:
        """Whether the tasks read `path` where it is, rather than a copy: what the run sheet
        tells a person before anything is sent (audit D1, D7). A runner elsewhere copies."""
        return False

    # ---- cloud data (#516) ---------------------------------------------------------------------

    def reads_bucket(self, source) -> bool:
        """Whether this place's steps read `source`'s bucket themselves, with keys they already
        have. Otherwise Nextflow downloads each object into the run's work folder."""
        return False

    def cloud_input(self, source, uri: str) -> str:
        """What Nextflow is given for one cloud object at this place (#651): the URI where the
        steps read the bucket themselves; else a signed, read-only link that expires, so no key
        leaves Wiener."""
        return uri if self.reads_bucket(source) else source.signed_link(uri)

    def reads_pattern(self, source) -> str | None:
        """`None` when this place can read a saved direct pipeline's cloud **pattern** over
        `source`; else why not. A pattern cannot be a link: it needs a place that lists the
        bucket with keys. New pipelines read a sheet of links and never ask (#650)."""
        return f"{self.label} cannot read a cloud pattern; rebuild the pipeline to read a sheet"

    def cannot_read(self, sources: list) -> list[str]:
        """Why this place cannot read these sources' patterns; empty when it can."""
        return [why for s in sources if (why := self.reads_pattern(s))]

    def source_environment(self, sources: list) -> dict[str, str]:
        """Keys Nextflow needs to read these sources' patterns here, in its environment only."""
        return {}

    # ---- afterwards ---------------------------------------------------------------------------

    def clean(self, run: Run) -> None:
        """Delete what this run left outside its own folder (audit D5). Nothing, here."""
        return None

    def check(self) -> list[Problem]:
        """What stops this runner from launching now; empty when nothing does."""
        return []
