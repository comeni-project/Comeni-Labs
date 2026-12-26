"""One choice in a download, as a class (2026-12-19).

**A new choice is one `DownloadOption` and one entry in `options.OPTIONS`.** The route, the menu,
the README and the zip walk that list and know nothing of what is in it.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import ClassVar

from comeni_core.artifact.pipeline import Pipeline
from comeni_core.zipstream import Entry

from mendel_api.services import bundle
from mendel_api.services.data import bindings
from mendel_api.settings import settings


@dataclass(frozen=True)
class Offer:
    """What an option would add to this download, or why it cannot."""

    detail: str = ""
    """What it holds, counted: "12 samples, 24 files"."""
    bytes: int = 0
    """Its size, when that is worth saying."""
    refused: str | None = None


@dataclass(frozen=True)
class Subject:
    """The kept pipeline a download is of."""

    draft_id: str
    name: str
    kept: bundle.Kept
    made_on: date

    @property
    def text(self) -> str:
        """`pipeline.yml` as kept."""
        return self.kept.text

    @property
    def pipeline(self) -> Pipeline:
        return self.kept.pipeline

    @cached_property
    def bound(self) -> bindings.Bindings:
        """What a run would be sent now, from the analysis's data. Read once, when first asked."""
        return bindings.for_draft(self.draft_id)[1]

    @property
    def roots(self) -> list[Path]:
        return settings.data_roots


@dataclass(frozen=True)
class Context:
    """What all the chosen options settle together, before any of them builds."""

    answers: dict[str, str]
    """The inputs this download answers: a path inside it, by parameter."""
    needs: list[str]
    """The inputs the person receiving it still gives."""


class DownloadOption(ABC):
    """One thing a download may hold."""

    key: ClassVar[str]
    label: ClassVar[str]
    about: ClassVar[str]
    default: ClassVar[bool] = False
    requires: ClassVar[str | None] = None
    """The key of an option this one is no use without."""
    notice: ClassVar[str] = ""
    """What a person should know before they share it, shown while it is chosen."""

    def offer(self, subject: Subject) -> Offer:
        return Offer()

    def answers(self, subject: Subject) -> dict[str, str]:
        """The pipeline's inputs it answers, each by a path inside the download."""
        return {}

    @abstractmethod
    def entries(self, subject: Subject, context: Context) -> list[Entry]:
        """Its files."""

    def readme(self, subject: Subject, context: Context) -> str:
        """Its section of the README, with a heading; empty for none."""
        return ""
