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
from comeni_core.settings import catalogue
from pydantic import BaseModel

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
    HOW_COMENI_WORKS = "toured_how_comeni_works"
    FORGE_TOKEN = "forge_token"
    REGISTRY_REPO = "registry_repository"
    FORGE_TOURED = "toured_the_forge"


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

        roots = self._roots if self._roots is not None else settings.person_roots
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
    """At least one analysis exists besides the example the tour opened."""

    key = FactKey.OWN_ANALYSIS

    def check(self) -> bool:
        from mendel_api.services import drafts

        example = _example_id()
        rows, total = drafts.list_drafts(limit=2)
        return total > 1 or any(r.id != example for r in rows)


class Toured(Fact):
    """A tour is finished: its id is in `system.tours_finished`."""

    def __init__(self, key: FactKey, tour: str):
        self.key, self._tour = key, tour

    def check(self) -> bool:
        return self._tour in _tours_finished()


class ForgeOnly(Fact):
    """A maintainer's fact: `None` with the forge off, so a user's card never asks it."""

    def __init__(self, inner: Fact):
        self.key, self._inner = inner.key, inner

    def check(self) -> bool | None:
        from mendel_api.settings import settings

        return self._inner.check() if settings.forge else None


_PUBLISHING_FOR = 600.0
"""How long GitHub's answer about the token is kept: Home asks on every visit."""
_publishing: dict[tuple[str, str], tuple[float, object]] = {}


def forget_publishing() -> None:
    """Drop the kept answer (a new token was saved, or a test starts clean)."""
    _publishing.clear()


def _publishing_check():
    """GitHub's answer about the token and repository, kept for ten minutes per token and
    repository (a digest of the token, never the token)."""
    import time

    from mendel_api.services import publishing_access

    key, now = (publishing_access.token_digest(), publishing_access.repository()), time.monotonic()
    kept = _publishing.get(key)
    if kept is None or now - kept[0] > _PUBLISHING_FOR:
        kept = (now, publishing_access.check())
        _publishing[key] = kept
    return kept[1]


class ForgeTokenWrites(Fact):
    """The forge's token can write to the registry repository."""

    key = FactKey.FORGE_TOKEN

    def check(self) -> bool | None:
        return _publishing_check().can_write


class RegistryReachable(Fact):
    """The registry repository can be reached."""

    key = FactKey.REGISTRY_REPO

    def check(self) -> bool | None:
        return _publishing_check().reachable


FACTS: tuple[Fact, ...] = (DataFiles(), Model(), Worker(), RegistryNewest(), OwnAnalysis(),
                           Toured(FactKey.HOW_COMENI_WORKS, "how-comeni-works"),
                           ForgeOnly(ForgeTokenWrites()), ForgeOnly(RegistryReachable()),
                           ForgeOnly(Toured(FactKey.FORGE_TOURED, "the-forge")))


class Onboarding(BaseModel):
    facts: dict[FactKey, bool | None]
    card_shown: bool
    """Whether the person left the card on (Settings › This install › Setup card on Home)."""
    tours_finished: list[str]
    example: str | None = None
    """The example analysis the tour opened, while it exists."""


def _tours_finished() -> list[str]:
    from mendel_api.services.installation import installation

    finished = str(installation().get(catalogue.TOURS_FINISHED) or "")
    return [t.strip() for t in finished.split(",") if t.strip()]


def _example_id() -> str | None:
    """The example analysis, if the tour opened one and it still exists."""
    from mendel_api.services import drafts
    from mendel_api.services.installation import installation

    kept = str(installation().get(catalogue.EXAMPLE_ANALYSIS) or "")
    if not kept:
        return None
    try:
        drafts.read(kept)
    except KeyError:
        return None
    return kept


EXAMPLE = Path(__file__).resolve().parents[5] / "examples" / "rnaseq.yml"
"""The example pipeline, at the repository root and at `/app` in the image."""
EXAMPLE_NAME = "Example: RNA-seq"


def open_example() -> str:
    """The example analysis: the one the tour opened before, or a new one from the example
    pipeline, remembered as the example so the setup card leaves it out of *your own*."""
    from mendel_api.identity import default_author
    from mendel_api.services import imported
    from mendel_api.services.installation import installation

    existing = _example_id()
    if existing:
        return existing
    opened = imported.open_file(EXAMPLE.read_text(), name=EXAMPLE_NAME, who=default_author())
    installation().put(catalogue.EXAMPLE_ANALYSIS.key, opened.draft_id, by=default_author())
    return opened.draft_id


def _answer(fact: Fact) -> bool | None:
    try:
        return fact.check()
    except Exception:  # noqa: BLE001 — one fact failing must not hide the others
        _log.warning("onboarding fact %s could not be answered", fact.key, exc_info=True)
        return None


def onboarding() -> Onboarding:
    """Every fact, whether the card is shown, and which tours are finished."""
    from mendel_api.services.installation import installation

    return Onboarding(
        facts={fact.key: _answer(fact) for fact in FACTS},
        card_shown=bool(installation().get(catalogue.SETUP_CARD)),
        tours_finished=_tours_finished(),
        example=_example_id(),
    )


# --- The example's test data (Run the example) ---------------------------------------------

EXAMPLE_FOLDER = "comeni-example"
"""Where the example's test data goes, inside the references folder: the one folder Comeni may
write, as the data folders are read-only."""


class ExampleDataView(BaseModel):
    """The test data as it stands on disk, and what the window at the tour's stop 7 says."""

    offered: bool
    """A references folder is configured, so the data can be downloaded here."""
    size: int
    minutes: int
    measured_on: str
    status: "StandardState"
    folder: str | None = None
    """Where the files are, once downloaded."""


def example_data_root() -> Path | None:
    from mendel_api.settings import settings

    return settings.reference_root / EXAMPLE_FOLDER if settings.reference_root else None


def example_data_view() -> ExampleDataView:
    from mendel_api.services import example_data
    from mendel_api.services.data import standard

    data, root = example_data.load(), example_data_root()
    status = standard.state(root, data.set) if root else standard.StandardState(state="absent")
    ready = status.state == "ready"
    return ExampleDataView(offered=root is not None, size=data.set.size,
                           minutes=data.measured_minutes, measured_on=data.measured_on,
                           status=status,
                           folder=str(root / data.set.set) if ready and root else None)


def download_example_data(*, client: httpx.Client | None = None) -> None:
    """Fetch and verify the test data into the references folder (the worker's job). Raises
    `standard.Failed`, having written why beside the set."""
    from mendel_api.services import example_data
    from mendel_api.services.data import standard

    root = example_data_root()
    if root is None:
        raise standard.Failed("no references folder is configured on this installation")
    root.mkdir(parents=True, exist_ok=True)
    standard.download(root, example_data.load().set, client=client)


from mendel_api.services.data.standard import StandardState  # noqa: E402 — for the model above

ExampleDataView.model_rebuild()
