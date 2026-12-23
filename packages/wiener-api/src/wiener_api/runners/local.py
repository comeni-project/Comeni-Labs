"""This machine: today's behaviour, unchanged, as a `Runner`."""

import os
from pathlib import Path
from typing import ClassVar

from wiener_api.models import Run
from wiener_api.runners.base import Runner
from wiener_api.runners.destination import InPlace


def resource_limits() -> str:
    """How big this machine is: **the definitive site fact**, and the reason the emitted
    config may state what a process *asks for* without knowing what it can *have*.

    `execution-boundary.md` §6: site facts live here and never in the artifact. nf-core's
    convention asks `process_medium` for 36 GB, which is right on a cluster and unschedulable on
    a laptop. Nextflow refuses rather than clamping, so without this the labels Mendel emits
    would stop every local run. `resourceLimits` is Nextflow's own clamp and replaced the old
    `check_max` helper. A batch runner does not add it: its queue decides what a task may have.
    """
    cpus = os.cpu_count() or 1
    try:
        pages = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        gigabytes = max(1, int(pages / 1024**3))
    except (ValueError, OSError):  # a platform without sysconf; be conservative rather than wrong
        gigabytes = 4
    return f"process.resourceLimits = [ cpus: {cpus}, memory: {gigabytes}.GB, time: 24.h ]\n"


class LocalRunner(Runner):
    """Tasks run here, reading each file where it is: a sample's file is linked into the run's
    own folder under its sample's name, and any other path is read in place."""

    kind: ClassVar[str] = "local"
    kind_label: ClassVar[str] = "This machine"
    remote: ClassVar[bool] = False
    console_shell: ClassVar[bool] = True

    def detail(self) -> str:
        return ""

    def how_it_runs(self) -> str:
        return "Every step runs here."

    def __init__(self, name: str = "local", label: str = "This machine"):
        super().__init__(name, label)

    def work_uri(self, run: Run, workdir: Path) -> str:
        return f"{workdir}/work"

    def site_config(self, run: Run) -> str:
        return resource_limits()

    def summary(self) -> str:
        cores = os.cpu_count() or 1
        return f"{cores} cores · steps run here, in containers"

    def reads_in_place(self, path: str) -> bool:
        return True

    def reads_pattern(self, source) -> str | None:
        """A saved direct pipeline's pattern is read with the source's keys in Nextflow's
        environment (`source_environment`): one folder, so one source and one set of keys."""
        return None

    def source_environment(self, sources: list) -> dict[str, str]:
        env: dict[str, str] = {}
        for s in sources:
            c = s.config
            if s.kind == "s3":
                env.update(AWS_ACCESS_KEY_ID=c.access_key_id,
                           AWS_SECRET_ACCESS_KEY=c.secret_access_key.get_secret_value(),
                           AWS_DEFAULT_REGION=c.region)
            elif s.kind == "azure":
                env.update(AZURE_STORAGE_ACCOUNT_NAME=c.storage_account,
                           AZURE_STORAGE_ACCOUNT_KEY=c.storage_account_key.get_secret_value())
        return env

    def destination(self, run: Run, workdir: Path, sources=None) -> InPlace:
        return InPlace(self, run, workdir, sources)
