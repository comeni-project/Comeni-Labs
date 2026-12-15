"""Load, validate, format, and explain the repository-wide diagnostic registry.

``diagnostics.yml`` is the source for emitted-code validation and generated reference
documentation. Diagnostics belong to the code that emits them rather than to laboratory registry
data, so all packages share this versioned registry through ``comeni-core``.
"""

from collections.abc import Iterator, Mapping
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from comeni_core import yaml_strict
from comeni_core.spell.marks import Line, Text

_REGISTRY_FILE = Path(__file__).with_name("diagnostics.yml")


class UnknownDiagnosticError(KeyError):
    """A code nothing declares.

    Raised rather than returned: emitting an undeclared code is a programming error in this
    repository, not a mistake a user made. `explain` is the one caller that answers rather than
    raises, because there a bad code is exactly a user's typo.
    """


class EmittedBy(StrEnum):
    """Subsystem ownership used to group generated diagnostic documentation."""

    CORE = "core"
    """Core models, declared-data loaders, and pipeline artifact validation."""
    COMPILER = "compiler"
    RESOLVER = "resolver"
    FORGE = "forge"
    AI = "ai"
    """Model access and validation of model output."""
    API = "api"
    AGENT = "agent"
    """The agents' conversations: turns, queueing and compaction (`mendel-agent`, #660)."""
    AUTHORING = "authoring"
    """Authoring protocol and session-state transitions."""
    WIENER = "wiener"
    """Pure run admission, management, and state transitions."""
    WIENER_API = "wiener-api"
    """Wiener persistence and service boundaries."""
    VENDOR = "vendor"
    """Maintainer-time source fetching and registry-layer checks."""


class DiagnosticSpec(BaseModel):
    """What a code *is*, as distinct from what one occurrence of it says.

    `summary` and `detail` stay at the check site, because they interpolate the actual
    mismatch — this contract, this declared value against that module's. Identity and standing
    advice are data, and that split is also what keeps templating out of this file: nothing
    here is interpolated.
    """

    model_config = ConfigDict(extra="forbid")

    code: str
    emitted_by: EmittedBy
    concern: Line
    says: Line
    """One line. It is rendered into a markdown table row, where a newline breaks the table
    silently rather than loudly."""
    fires_on: list[str]
    refuses: bool
    fix: Text
    explanation: Text


def _load() -> dict[str, DiagnosticSpec]:
    """Read and validate the registry, refusing duplicate YAML keys."""
    raw = yaml_strict.load(_REGISTRY_FILE)
    return {code: DiagnosticSpec(code=code, **body) for code, body in sorted(raw.items())}


class _Registry(Mapping[str, DiagnosticSpec]):
    """Every declared diagnostic, read from `diagnostics.yml` when first asked for (#578).

    Loading the file (about 200 KB and 200 models) at import was 17 to 29 ms of every CLI start
    and test collection, whether or not a diagnostic was ever looked up. A `Mapping`, so
    `from comeni_core.diagnostics import REGISTRY` keeps working wherever it is written."""

    def __init__(self) -> None:
        self._specs: dict[str, DiagnosticSpec] | None = None

    def _loaded(self) -> dict[str, DiagnosticSpec]:
        if self._specs is None:
            self._specs = _load()
        return self._specs

    def __getitem__(self, code: str) -> DiagnosticSpec:
        return self._loaded()[code]

    def __iter__(self) -> Iterator[str]:
        return iter(self._loaded())

    def __len__(self) -> int:
        return len(self._loaded())

    def __contains__(self, code: object) -> bool:
        return code in self._loaded()


REGISTRY: Mapping[str, DiagnosticSpec] = _Registry()


def spec_for(code: str) -> DiagnosticSpec:
    if code not in REGISTRY:
        raise UnknownDiagnosticError(
            f"{code} is not a declared diagnostic. Declare it in comeni_core/diagnostics.yml. "
            f"Known: {', '.join(sorted(REGISTRY))}"
        )
    return REGISTRY[code]


def coded(code: str, message: str) -> str:
    """Prefix a message with a declared code, rejecting unknown emission sites."""
    if code not in REGISTRY:
        raise UnknownDiagnosticError(
            f"{code} is not a declared diagnostic. Declare it in "
            f"comeni_core/diagnostics.yml, or fix the code.\n"
            f"Known: {', '.join(sorted(REGISTRY))}"
        )
    return f"{code}: {message}"


def explain(code: str) -> str:
    """Return long-form help, or a helpful known-code list for an unknown code."""
    if code not in REGISTRY:
        return (
            f"{code} is not a diagnostic this version emits.\n"
            f"Known: {', '.join(sorted(REGISTRY))}"
        )
    spec = REGISTRY[code]
    # What to write is the most actionable part, and it was readable only in the YAML (#67).
    fix = "\n".join(f"  {line}" if line else "" for line in spec.fix.rstrip().splitlines())
    return f"{code}: {spec.says}\n\n{spec.explanation.rstrip()}\n\nFix:\n{fix}"
