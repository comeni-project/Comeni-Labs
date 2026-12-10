"""A module's history: its files at a commit, and what changed between two (forge plan, slice 1).

What a proposal shows first is what changed upstream, the way every update bot leads with it. A
source that keeps history (nf-core's git clone) implements `ModuleHistory`; one that does not
(pegi3s) says so with `NoHistory`, and its proposals show files without a diff.
"""

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, ConfigDict

from mendel_forge.source import SourceUnavailable


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class FileChange(_Frozen):
    path: str
    """Relative to the module's folder (`main.nf`, `tests/main.nf.test`)."""
    unified: str
    """The unified diff of this file."""


class CommitNote(_Frozen):
    sha: str
    at: datetime
    subject: str


class ModuleDiff(_Frozen):
    module: str
    from_commit: str
    to_commit: str
    files: tuple[FileChange, ...] = ()
    commits: tuple[CommitNote, ...] = ()
    """Newest first: the commits between the two that touched the module."""


class ModuleHistory(Protocol):
    available: bool

    def files_at(self, module: str, commit: str) -> dict[str, str]:
        """The module's files at `commit`, by path relative to its folder."""

    def diff(self, module: str, from_commit: str, to_commit: str) -> ModuleDiff: ...


class NoHistory:
    """A source without history: asked anyway, it says so."""

    available = False

    def files_at(self, module: str, commit: str) -> dict[str, str]:
        raise SourceUnavailable("this source keeps no history of its modules")

    def diff(self, module: str, from_commit: str, to_commit: str) -> ModuleDiff:
        raise SourceUnavailable("this source keeps no history of its modules")
