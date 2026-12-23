"""What a published file is, from its name (audit 4, X19): how the Outputs tab files and badges
it. One class per kind, asked in order; the browser reads the answer on each file."""

import re
from abc import ABC, abstractmethod
from pathlib import PurePosixPath
from typing import ClassVar

from comeni_core.artifact.outputs import MEASURED_SUFFIX


class OutputKind(ABC):
    kind: ClassVar[str]
    label: ClassVar[str]
    plural: ClassVar[str]
    result: ClassVar[bool] = True
    """It is what the pipeline made, not a record of how it ran."""
    feeds: ClassVar[bool] = True
    """It is data a later step may read: listed under what a file was made from."""

    @abstractmethod
    def claims(self, path: PurePosixPath) -> bool:
        """Whether a file at `path` (relative to its process's folder) is of this kind."""


def _ends(pattern: str):
    found = re.compile(pattern)
    return lambda path: bool(found.search(path.name.lower()))


class FactOutput(OutputKind):
    kind, label, plural, result = "fact", "Measurement", "Measurements", False

    def claims(self, path):
        return path.name.lower().endswith(MEASURED_SUFFIX)


class IndexOutput(OutputKind):
    kind, label, plural, feeds = "index", "Index", "Indexes", False
    _named = staticmethod(_ends(r"\.(bai|csi|crai|fai|tbi)$"))

    def claims(self, path):
        """An index's own ending, or a file in an index's folder (`star_index/SA`)."""
        folder = path.parent.name.lower()
        return self._named(path) or folder.endswith("index") or folder.endswith("_idx")


class AlignmentOutput(OutputKind):
    kind, label, plural = "alignment", "Alignment", "Alignments"
    claims = staticmethod(_ends(r"\.(bam|cram|sam)$"))


class ReadsOutput(OutputKind):
    kind, label, plural = "reads", "Reads", "Reads"
    claims = staticmethod(_ends(r"\.(f(ast)?q)(\.gz)?$"))


class TableOutput(OutputKind):
    kind, label, plural = "table", "Table", "Tables"

    def claims(self, path):
        name = path.name.lower()
        return bool(re.search(r"\.(tsv|csv|tab|counts?)$", name)) and not name.endswith(".out.tab")


class LogOutput(OutputKind):
    kind, label, plural, result, feeds = "log", "Log or report", "Logs and reports", False, False

    def claims(self, path):
        name = path.name.lower()
        return (bool(re.search(r"(\.log|\.out|\.txt|\.summary|\.html|\.json|_report.*)$", name))
                or name.endswith(".out.tab"))


class OtherOutput(OutputKind):
    kind, label, plural = "other", "Other", "Other"

    def claims(self, path):
        return True


OUTPUT_KINDS: tuple[OutputKind, ...] = (FactOutput(), IndexOutput(), AlignmentOutput(),
                                        ReadsOutput(), TableOutput(), LogOutput())
"""Every kind but the fallback, in the order they are asked: the first that claims a file wins."""
OTHER = OtherOutput()


def kind_of_file(name: str) -> OutputKind:
    """The kind of a file named `name` within its process's folder."""
    path = PurePosixPath(name)
    return next((k for k in OUTPUT_KINDS if k.claims(path)), OTHER)
