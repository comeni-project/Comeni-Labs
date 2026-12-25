"""The browser keeps no table of a served kind and compares no served kind's id (audit 4,
X7-X19): run phases, runners, cloud sources, providers and output kinds are read from the API.
It keeps one table, a tone to its colour (`ui/tones.ts`)."""

import re

from comeni_core.settings.providers import PROVIDERS
from support.paths import ROOT
from wiener_api.runners import KINDS
from wiener_api.sources import SOURCE_KINDS
from wiener_core.state import RunPhase

FRONTEND = ROOT / "frontend/src"
PHASES = [p.value for p in RunPhase]
RUNNERS = list(KINDS)
SOURCES = list(SOURCE_KINDS)
PROVIDER_IDS = [p.id for p in PROVIDERS]
EXCEPTIONS: dict[str, str] = {
    "frontend/src/build/useGate.ts": "a gate's states (queued, running), not a run's phases",
    "frontend/src/analysis/run/Steps.tsx": "a step's own states (done, running, waiting, failed) "
                                           "and their marks, not a run's phases",
    "frontend/src/analysis/run/useRuns.ts": "the run's task counts (succeeded, failed, running), "
                                            "not a table of phases",
    "frontend/src/analysis/run/fixtures.ts": "a test fixture's task counts",
}


def _alt(ids: list[str]) -> str:
    return "|".join(re.escape(i) for i in ids)


def _keyed(ids: list[str]) -> re.Pattern:
    """An object literal with two of `ids` as keys, on one line."""
    key = rf"""["']?(?:{_alt(ids)})["']?\s*:"""
    return re.compile(rf"""{{[^{{}}]*\b{key}[^{{}}]*\b{key}""")


def _families() -> dict[str, list[re.Pattern]]:
    assert PHASES and RUNNERS and SOURCES and PROVIDER_IDS
    return {
        "phase": [re.compile(rf"""\.phase\s*[!=]==\s*["'](?:{_alt(PHASES)})["']"""),
                  _keyed(PHASES)],
        "runner": [re.compile(rf"""\.kind\s*[!=]==\s*["'](?:{_alt(RUNNERS)})["']"""),
                   _keyed([r for r in RUNNERS if r != "local"])],
        "source": [re.compile(rf"""\.kind\s*[!=]==\s*["'](?:{_alt(SOURCES)})["']"""),
                   _keyed(SOURCES)],
        "provider": [re.compile(rf"""\.provider\s*[!=]==\s*["'](?:{_alt(PROVIDER_IDS)})["']"""),
                     re.compile(rf"""\bid:\s*["'](?:{_alt(PROVIDER_IDS)})["']""")],
        "output": [re.compile(
            r"""return\s+["'](?:alignment|bam|index|reads|table|log|fact)["']""")],
    }


def _hits(text: str) -> list[str]:
    return [f"{family}:{n}" for family, patterns in _families().items()
            for n, line in enumerate(text.splitlines(), 1) if any(p.search(line) for p in patterns)]


def test_no_kind_table_in_the_browser():
    paths = [p for p in sorted(FRONTEND.rglob("*.ts*"))
             if "/api/" not in str(p) and ".test." not in p.name and p.suffix in {".ts", ".tsx"}]
    assert len(paths) > 100
    found = {str(p.relative_to(ROOT)): _hits(p.read_text()) for p in paths}
    assert {k: v for k, v in found.items() if v and k not in EXCEPTIONS} == {}


def test_a_planted_table_is_caught():
    assert _hits('const X = { awsbatch: "AWS Batch", ssh: "SSH" };')
    assert _hits('if (run.phase === "succeeded") return 1;')
