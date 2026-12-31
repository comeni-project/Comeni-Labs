"""Where a run executes: one `Runner` per place (#618).

**The launcher owns what is the same everywhere**: claiming the run, copying the artifact,
reporting to the ingest app, `--outdir`, the terminal Nextflow draws into and the pid that
cancels it. **A runner owns what differs by place**: the executor profile, where the work
directory is, the site facts it adds to `site.config`, the credentials Nextflow needs, how the
inputs reach the tasks, and what to delete afterwards. Nothing else in Wiener branches on a
runner's kind.

Staging is a template method. Every file's place is planned once (`comeni_core.data.placement`), the
same for every runner, and the runner's `destination` only delivers each one. Only the files the
parameters name are staged, never their folders (safety audit D1).
"""

import csv
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, NamedTuple

from comeni_core.data.dataset import DataFile
from comeni_core.data.placement import Placement, deliver, plan
from comeni_core.runtime import Runtime

from wiener_api.models import Run

if TYPE_CHECKING:
    from wiener_api.runners.destination import RunDestination


@dataclass(frozen=True)
class Problem:
    """Something that stops this runner from launching, as a person reads it."""

    what: str


class Staged(NamedTuple):
    """A run's inputs, delivered."""

    params: dict[str, object]
    placement: Placement
    where: dict[str, str]
    """Each place's address. **It can hold a signed link**, so it is never kept."""


def _is_table(value: object) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(r, dict) for r in value)


class Runner(ABC):
    """A place a run executes. Subclasses say what differs; the template does the rest."""

    kind: ClassVar[str]
    """The kind of place (`local`, `awsbatch`), which is also the executor profile's name."""
    kind_label: ClassVar[str]
    """The kind as a person reads it: *AWS Batch*, *Cluster over SSH*."""
    says: ClassVar[str] = ""
    """What a place of this kind does, in a few words, as the form offers it."""
    remote: ClassVar[bool] = True
    """Its steps run elsewhere, so the files a run uses are copied there for that run."""
    reads: ClassVar[frozenset[str] | None] = None
    """The kinds of cloud data its steps read themselves (`DataSource.kind`); `None` for a place
    that reads any kind, its own way."""
    console_shell: ClassVar[bool] = False
    """Whether Run → Console may open a shell beside the run (audit D6: only on this machine)."""
    runtimes: ClassVar[frozenset[Runtime]] = frozenset(Runtime)
    """The container runtimes a place of this kind can have (audit 5)."""
    at_once: int | None = None
    """How many of this place's runs launch or run at once, `None` for no limit: the place's own
    field, or for this computer its setting (the run queue in Postgres, goal 3)."""

    def __init__(self, name: str, label: str):
        self.name = name
        self.label = label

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

    @property
    def runtime(self) -> Runtime:
        """What runs each step's container here: the only one a kind can have, else the
        installation's, unless the place says."""
        from wiener_api.settings import settings

        if len(self.runtimes) == 1:
            return next(iter(self.runtimes))
        return settings.container_profile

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
    def destination(self, run: Run, workdir: Path, sources=None) -> "RunDestination":
        """Where this run's files are delivered."""

    def stage(self, run: Run, params: dict[str, object], workdir: Path, sources=None,
              known: Iterable[DataFile] = ()) -> Staged:
        """Every file these parameters name delivered, and each parameter as the tasks read it: a
        samplesheet is written as a CSV in the run's folder. `known` is the run's dataset, which
        says what each file was found as. The paths and URIs were checked before this."""
        placement = plan(params, known)
        where = deliver(placement, self.destination(run, workdir, sources))
        written = {name: self._samplesheet(name, value, workdir) if _is_table(value) else value
                   for name, value in placement.answered(where).items()}
        return Staged(written, placement, where)

    @staticmethod
    def _samplesheet(name: str, rows: list[dict], workdir: Path) -> str:
        """A samplesheet as a CSV in the run's own folder, never in a table (invariant 15): every
        row's columns in first-seen order so a short first row drops none, and quoted where a
        cell needs it."""
        columns = list(dict.fromkeys(column for row in rows for column in row))
        path = workdir / f"{name}.csv"
        with path.open("w", newline="") as sheet:
            out = csv.writer(sheet, lineterminator="\n")
            out.writerow(columns)
            out.writerows([str(row.get(column, "")) for column in columns] for row in rows)
        return str(path)

    def summary(self) -> str:
        """One line a person reads under the runner's name: where, and on what."""
        return ""

    def destination_uri(self) -> str:
        """Where a run's copies go, e.g. `s3://lab-bucket/comeni/`; empty for this machine."""
        return ""

    def detail(self) -> str:
        """What it is, after its own label: its kind, or for a cluster its scheduler."""
        return self.kind_label

    def how_it_runs(self) -> str:
        """Where Nextflow and the steps run, in one sentence, as the run sheet says it."""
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

    def fetch_results(self, run: Run, workdir: Path) -> None:
        """Bring this run's results home again. Nothing, where the head publishes them here."""
        return None

    def clean(self, run: Run) -> None:
        """Delete what this run left outside its own folder (audit D5). Nothing, here."""
        return None

    def check(self) -> list[Problem]:
        """What stops this runner from launching now; empty when nothing does."""
        return []
