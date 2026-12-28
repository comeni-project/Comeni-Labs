"""What runs each step's container (audit 5, plan C).

A closed list: the emitted `nextflow.config` declares one profile per member
(`mendel_compiler.emit`), Wiener asks Nextflow for one of them per place to run, and a test holds
the two equal. Conda and shipped binaries are not a container profile and are not here.
"""

from enum import StrEnum


class Runtime(StrEnum):
    DOCKER = "docker"
    PODMAN = "podman"
    SINGULARITY = "singularity"
    APPTAINER = "apptainer"

    @property
    def label(self) -> str:
        return self.value.capitalize()
