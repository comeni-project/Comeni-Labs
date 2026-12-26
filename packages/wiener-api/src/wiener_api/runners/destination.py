"""Where each runner puts a run's files (audit 2, 2026-12-20).

`comeni_core.data.placement` decides every file's place; a destination here only delivers one to it,
checks what arrived, and says at what address the tasks read it. The download is the same idea in
Mendel (`services.data.portable`).
"""

from __future__ import annotations

import json
from abc import abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from comeni_core.data.placement import Destination, Placed, is_cloud

from wiener_api.runners.store import ObjectStore, StoreError

if TYPE_CHECKING:
    from wiener_api.models import Run
    from wiener_api.runners.base import Runner


class RunDestination(Destination):
    """A run's files at one runner. A cloud object is handed over as that runner reads it (#651);
    a subclass says what happens to a file of this machine."""

    def __init__(self, runner: Runner, run: Run, workdir: Path, sources=None) -> None:
        self.runner = runner
        self.run = run
        self.workdir = workdir
        self.sources = sources

    def deliver(self, placed: Placed) -> str:
        if not is_cloud(placed.file.at):
            return self.local(placed)
        source = self.sources.owner(placed.file.at) if self.sources is not None else None
        if source is None:
            raise ValueError(f"{placed.file.at} is in no cloud data source")
        if placed.renamed:
            raise ValueError("a cloud file cannot be given another name; rebuild the pipeline")
        return self.runner.cloud_input(source, placed.file.at)

    @abstractmethod
    def local(self, placed: Placed) -> str:
        """Deliver a file of this machine."""

    def _link(self, placed: Placed, target: str) -> Path:
        """The file under the name it must have, in the run's own folder."""
        link = self.workdir / placed.to
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(target)
        return link


class InPlace(RunDestination):
    """This machine: each file is read where it is, or through a link under its sample's key."""

    def local(self, placed: Placed) -> str:
        return str(self._link(placed, placed.file.at)) if placed.renamed else placed.file.at


class InStore(RunDestination):
    """A batch service: its tasks read the runner's store, so each file is uploaded there."""

    def __init__(self, runner: Runner, run: Run, workdir: Path, sources, store: ObjectStore):
        super().__init__(runner, run, workdir, sources)
        self._store = store

    def local(self, placed: Placed) -> str:
        key = f"runs/{self.run.id}/inputs/{placed.to}"
        path = Path(placed.file.at)
        self._store.put(path, key)
        sent, arrived = path.stat().st_size, self._store.size(key)
        if arrived != sent:
            raise StoreError(f"{placed.file.name} did not arrive whole: {arrived or 0} of {sent} "
                             "bytes")
        return self._store.uri(key)


class OnCluster(RunDestination):
    """A host over SSH: a file in the shared folder is read there; any other is copied by the
    session (`ssh_session`), **under its place's name**, which rsync checks as it goes."""

    LIST = "ssh-inputs.json"

    def __init__(self, runner: Runner, run: Run, workdir: Path, sources, remote: str):
        super().__init__(runner, run, workdir, sources)
        self._remote = remote
        self.copies: list[tuple[str, str]] = []
        """Each file to copy, and its place under the run's `inputs/` there."""

    def local(self, placed: Placed) -> str:
        at = self.runner.shared(placed.file.at)
        if at is None:
            self.copies.append((placed.file.at, placed.to))
            at = f"{self._remote}/inputs/{placed.to}"
        if not placed.renamed:
            return at
        self._link(placed, at)  # carried to the cluster as a link, with the run's folder
        return f"{self._remote}/{placed.to}"

    def finished(self) -> None:
        (self.workdir / self.LIST).write_text(json.dumps(sorted(self.copies), indent=2))


