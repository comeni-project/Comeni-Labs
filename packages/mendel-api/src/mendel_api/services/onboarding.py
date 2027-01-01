"""What the setup card reads: each fact about this install, answered where its data is.

**One class per fact, in one registry.** A fact has a key the browser's setup card names and a
`check()` that answers `True`, `False`, or `None` when it cannot tell (Wiener away, no release ever
checked). `None` shows as not done, never as an error: the card is a guide, not a health check.
The card's lines, their copy and the guides they open are the browser's (`onboarding/steps.ts`);
what is true about the install is answered here, once, as `/attention` answers what needs a
person.
"""

import logging
import os
from abc import ABC, abstractmethod
from enum import StrEnum
from pathlib import Path

import httpx
from pydantic import BaseModel

from comeni_core.settings import catalogue

_log = logging.getLogger(__name__)

_DEPTH = 2
"""How deep a data folder is looked into for a first file: samples are usually one level down."""


class FactKey(StrEnum):
    """What the setup card can ask about. A new fact is a new member and a new class below."""

    DATA_FILES = "data_files"
    MODEL = "model"
    WORKER = "worker"
    REGISTRY_NEWEST = "registry_newest"
    OWN_ANALYSIS = "own_analysis"


class Fact(ABC):
    key: FactKey

    @abstractmethod
    def check(self) -> bool | None:
        """Whether it is true here; `None` when this install cannot say."""


class DataFiles(Fact):
    """The data folders hold at least one file a person put there (hidden files are not)."""

    key = FactKey.DATA_FILES

    def __init__(self, roots: list[Path] | None = None):
        self._roots = roots

    def check(self) -> bool:
        from mendel_api.settings import settings

        roots = self._roots if self._roots is not None else settings.data_roots
        return any(_holds_a_file(Path(root), _DEPTH) for root in roots)


def _holds_a_file(folder: Path, depth: int) -> bool:
    try:
        with os.scandir(folder) as entries:
            visible = [e for e in entries if not e.name.startswith(".")]
    except OSError:
        return False
    if any(e.is_file() for e in visible):
        return True
    return depth > 0 and any(_holds_a_file(Path(e.path), depth - 1) for e in visible if e.is_dir())


class Model(Fact):
    """A model is configured, so AI help answers."""

    key = FactKey.MODEL

    def check(self) -> bool:
        from mendel_api.settings import model_access

        return model_access() is not None


class Worker(Fact):
    """A worker is here to start runs: Wiener's answer, asked with a short timeout."""

    key = FactKey.WORKER
    _TIMEOUT = 2.0

    def __init__(self, transport: httpx.BaseTransport | None = None):
        self._transport = transport

    def check(self) -> bool | None:
        from mendel_api.settings import settings

        if not settings.wiener_url:
            return None
        token = settings.wiener_token.get_secret_value()
        try:
            with httpx.Client(base_url=settings.wiener_url.rstrip("/"), timeout=self._TIMEOUT,
                              transport=self._transport,
                              headers={"Authorization": f"Bearer {token}"} if token else {}) as c:
                answer = c.get("/api/wiener/workers")
                answer.raise_for_status()
                present = answer.json().get("present")
        except (httpx.HTTPError, ValueError):
            return None
        return present if isinstance(present, bool) else None


class RegistryNewest(Fact):
    """The registry in use is the newest published; `None` before any release was checked."""

    key = FactKey.REGISTRY_NEWEST

    def check(self) -> bool | None:
        from mendel_api.services import registry_releases

        releases = registry_releases.versions().releases
        return releases[0].in_use if releases else None


class OwnAnalysis(Fact):
    """At least one analysis exists."""

    key = FactKey.OWN_ANALYSIS

    def check(self) -> bool:
        from mendel_api.services import drafts

        return drafts.list_drafts(limit=1)[1] > 0


FACTS: tuple[Fact, ...] = (DataFiles(), Model(), Worker(), RegistryNewest(), OwnAnalysis())


class Onboarding(BaseModel):
    facts: dict[FactKey, bool | None]
    card_shown: bool
    """Whether the person left the card on (Settings › This install › Setup card on Home)."""
    tours_finished: list[str]


def _answer(fact: Fact) -> bool | None:
    try:
        return fact.check()
    except Exception:  # noqa: BLE001 — one fact failing must not hide the others
        _log.warning("onboarding fact %s could not be answered", fact.key, exc_info=True)
        return None


def onboarding() -> Onboarding:
    """Every fact, whether the card is shown, and which tours are finished."""
    from mendel_api.services.installation import installation

    settings_here = installation()
    finished = str(settings_here.get(catalogue.TOURS_FINISHED) or "")
    return Onboarding(
        facts={fact.key: _answer(fact) for fact in FACTS},
        card_shown=bool(settings_here.get(catalogue.SETUP_CARD)),
        tours_finished=[t.strip() for t in finished.split(",") if t.strip()],
    )
