"""This machine: today's behaviour, unchanged, as a `Runner`."""

import os
from pathlib import Path
from typing import ClassVar

from wiener_api.models import Run
from wiener_api.runners.base import Runner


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
    console_shell: ClassVar[bool] = True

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

    def place_file(self, run: Run, path: str, key: str) -> str:
        return path

    def place_sample(self, run: Run, path: str, key: str, workdir: Path) -> None:
        link = workdir / key
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(path)

    def sample_folder(self, run: Run, name: str, workdir: Path) -> str:
        folder = workdir / name
        folder.mkdir(parents=True, exist_ok=True)
        return str(folder)
