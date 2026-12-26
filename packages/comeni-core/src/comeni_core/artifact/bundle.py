"""`Bundle`: the files that run, and the identity of running them (audit 3, 2026-12-20).

*Does this run the same?* is asked of the bytes that will run, so no field can be forgotten: the
workflow, its config and all the tool code. A pipeline's reasons, reviews and citations are not
here, and changing one does not make another pipeline to run.

A saved `pipeline.yml` carries the identity (`emitted.runs`). Whoever is about to run the files
works it out again from what they hold.
"""

import hashlib
from collections.abc import Iterable
from pathlib import Path
from typing import ClassVar, Self

from comeni_core.identity import Identified, Kind

WORKFLOW = "main.nf"
CONFIG = "nextflow.config"
EMITTED_FILES = (WORKFLOW, CONFIG)
"""The files emission writes, in order (`mendel_compiler.emission`)."""
CODE = "modules/"


def runs(name: str) -> bool:
    """Whether a file of a pipeline's folder is part of what runs. A README, a report, a test's
    samplesheet and `pipeline.yml` itself are not."""
    return name in (WORKFLOW, CONFIG) or name.startswith(CODE)


class Bundle(Identified):
    """What runs: each file's name with the sha256 of its bytes."""

    kind: ClassVar[Kind] = Kind.RUN

    files: dict[str, str]

    @classmethod
    def of(cls, files: Iterable[tuple[str, bytes]]) -> Self:
        """The bundle among `files`, whatever else is with them."""
        return cls(files={name: hashlib.sha256(data).hexdigest()
                          for name, data in files if runs(name)})

    @classmethod
    def in_directory(cls, directory: Path) -> Self:
        """The bundle a pipeline's folder holds now."""
        found = [directory / WORKFLOW, directory / CONFIG, *(directory / CODE).rglob("*")]
        return cls.of((path.relative_to(directory).as_posix(), path.read_bytes())
                      for path in sorted(found) if path.is_file())

    def differs(self, other: "Bundle") -> list[str]:
        """The files that are not the same in both, sorted."""
        return sorted(name for name in self.files.keys() | other.files.keys()
                      if self.files.get(name) != other.files.get(name))
