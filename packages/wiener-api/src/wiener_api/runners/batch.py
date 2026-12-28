"""A cloud batch service, as a `Runner` (#618): the shared template for AWS and Azure Batch.

**Nextflow's head runs here** (audit D2), so its events reach the local ingest app as they do
for a local run, and nothing Comeni runs is reachable from outside. Only the tasks run in the
cloud. They cannot read this machine's disk, so every input the run names is uploaded to the
runner's store under `runs/<run>/inputs/`, and the work directory is `runs/<run>/work/` there.

**Results come home** (audit D5): `--outdir` stays the run's local folder, and the head
publishes into it from the store. `clean` deletes `runs/<run>/`, uploads and work together.

A subclass says only what differs between clouds: its executor lines, its credentials as
process environment, and how to check its queue.
"""

from abc import abstractmethod
from pathlib import Path

from comeni_core.runtime import Runtime

from wiener_api.models import Run
from wiener_api.runners.base import Problem, Runner
from wiener_api.runners.destination import InStore
from wiener_api.runners.store import ObjectStore


class BatchRunner(Runner):
    """Tasks on a batch service, reading their inputs from an object store."""

    runtimes = frozenset({Runtime.DOCKER})
    """The batch services start containers themselves, with Docker."""

    @property
    def runtime(self) -> Runtime:
        return Runtime.DOCKER

    def __init__(self, name: str, label: str, store: ObjectStore):
        super().__init__(name, label)
        self.store = store

    def destination_uri(self) -> str:
        return self.store.uri("")

    def how_it_runs(self) -> str:
        return f"Nextflow runs here; each step runs on {self.kind_label} ({self.summary()})."

    @staticmethod
    def _under(run: Run, rest: str) -> str:
        return f"runs/{run.id}/{rest}"

    def work_uri(self, run: Run, workdir: Path) -> str:
        return self.store.uri(self._under(run, "work"))

    def destination(self, run: Run, workdir: Path, sources=None) -> InStore:
        return InStore(self, run, workdir, sources, self.store)

    def clean(self, run: Run) -> None:
        self.store.delete(self._under(run, ""))

    def check(self) -> list[Problem]:
        return self.store.check() + self.check_service()

    @abstractmethod
    def check_service(self) -> list[Problem]:
        """Whether the batch service will take a job: its queue exists and accepts work."""

