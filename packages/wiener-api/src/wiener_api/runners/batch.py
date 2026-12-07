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

from wiener_api.models import Run
from wiener_api.runners.base import Problem, Runner
from wiener_api.runners.store import ObjectStore


class BatchRunner(Runner):
    """Tasks on a batch service, reading their inputs from an object store."""

    def __init__(self, name: str, label: str, store: ObjectStore):
        super().__init__(name, label)
        self.store = store

    @staticmethod
    def _under(run: Run, rest: str) -> str:
        return f"runs/{run.id}/{rest}"

    def work_uri(self, run: Run, workdir: Path) -> str:
        return self.store.uri(self._under(run, "work"))

    def place_file(self, run: Run, path: str, key: str) -> str:
        where = self._under(run, f"inputs/{key}")
        self.store.put(Path(path), where)
        return self.store.uri(where)

    def place_sample(self, run: Run, path: str, key: str, workdir: Path) -> None:
        self.store.put(Path(path), self._under(run, f"inputs/{key}"))

    def sample_folder(self, run: Run, name: str, workdir: Path) -> str:
        return self.store.uri(self._under(run, f"inputs/{name}"))

    def clean(self, run: Run) -> None:
        self.store.delete(self._under(run, ""))

    def check(self) -> list[Problem]:
        return self.store.check() + self.check_service()

    @abstractmethod
    def check_service(self) -> list[Problem]:
        """Whether the batch service will take a job: its queue exists and accepts work."""

