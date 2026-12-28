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

def declared_profiles(config: str) -> set[str]:
    """The profile names a `nextflow.config`'s `profiles {` block declares, read by brace depth
    rather than layout: what Wiener checks a place's runtime against, and what the compiler's
    test reads back from `emit_config` (audit 5). Empty when there is no such block."""
    start = config.find("profiles {")
    if start < 0:
        return set()
    names, depth, word = set(), 0, ""
    for char in config[start + len("profiles {"):]:
        if char == "{":
            if depth == 0 and word.strip():
                names.add(word.split()[-1])
            depth += 1
            word = ""
        elif char == "}":
            if depth == 0:
                break
            depth -= 1
            word = ""
        elif char == "\n":
            word = ""
        elif depth == 0:
            word += char
    return names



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
