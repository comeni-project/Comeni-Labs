"""The browser keeps no table of a served kind and compares no served kind's id (audit 4,
X7-X19): run phases, runners, cloud sources, providers and output kinds are read from the API.
It keeps one table, a tone to its colour (`ui/tones.ts`).

The file is scanned whole, so a table written over several lines is seen; each allowed line is
named with its reason, never a whole file."""

import re

from comeni_core.settings.providers import PROVIDERS
from support.paths import ROOT
from wiener_api.runners import KINDS
from wiener_api.sources import SOURCE_KINDS
from wiener_core.state import RunPhase

FRONTEND = ROOT / "frontend/src"
IDS = {
    "phase": [p.value for p in RunPhase],
    "runner": list(KINDS),
    "source": list(SOURCE_KINDS),
    "provider": [p.id for p in PROVIDERS],
}
CONTEXT = {"phase": "phase", "runner": "kind|runner|executor", "source": "kind",
           "provider": "provider"}
"""What a value compared with a family's id is called: `run.phase === "lost"`, `r.kind !== …`."""
SHARED = {"running", "failed", "local", "ollama", "openai", "custom"}
"""Ids that are also ordinary words for other things (a scan that failed, a step running): a table
or list counts only with an id no other state uses."""
EXCEPTIONS: dict[tuple[str, str], str] = {
    ("frontend/src/analysis/run/fixtures.ts", 'phase === "running" ? null'):
        "a test fixture building a run row in a given phase",
    ("frontend/src/analysis/run/fixtures.ts", "counts: { succeeded:"):
        "a test fixture's task counts, which share words with phases",
    ("frontend/src/analysis/run/useRuns.ts", "counts: { succeeded: number"):
        "the run's task counts, which share words with phases",
    ("frontend/src/build/useGate.ts", 'const LIVE = ["queued", "running"]'):
        "a gate's own states, not a run's phases",
}
"""(file, a fragment of the line) → why that line may name a served id."""


def _alt(ids: list[str]) -> str:
    return "|".join(re.escape(i) for i in sorted(ids, key=len, reverse=True))


def _patterns(family: str) -> list[tuple[re.Pattern, bool]]:
    """Each shape, and whether a match must hold an id no other state uses."""
    ids, ctx = IDS[family], CONTEXT[family]
    word = rf"""["'](?:{_alt(ids)})["']"""
    key = rf"""(?:^|[{{,\s])["']?(?:{_alt(ids)})["']?\s*:"""
    return [
        (re.compile(rf"""(?:{ctx})[\w.?\]]*\)?\s*[!=]==\s*{word}|{word}\s*[!=]==\s*[\w.?]*(?:{ctx})"""),
         False),                                                       # run.phase === "lost"
        (re.compile(rf"""\bcase\s+{word}\s*:"""), True),               # case "cancelled":
        # ["failed", "lost"], and { lost: …, failed: … } over several lines
        (re.compile(rf"""\[[^\]]*{word}[^\]]*{word}[^\]]*\]"""), True),
        (re.compile(rf"""{{[^{{}}]*?{key}[^{{}}]*?{key}""", re.S | re.M), True),
    ] + ([(re.compile(rf"""\bid:\s*{word}"""), False)]               # [{{ id: "openai" }}]
         if family == "provider" else [])


OUTPUT = re.compile(r"""return\s+["'](?:alignment|bam|index|reads|table|log|fact)["']""")


def _distinctive(text: str, family: str) -> bool:
    return any(re.search(rf"""\b{re.escape(i)}\b""", text)
               for i in IDS[family] if i not in SHARED)


def _hits(text: str) -> list[tuple[str, int, str]]:
    assert all(IDS.values())
    lines = text.splitlines()
    found = []
    for family in IDS:
        for pattern, needs_own in _patterns(family):
            for m in pattern.finditer(text):
                if needs_own and not _distinctive(m.group(0), family):
                    continue
                n = text.count("\n", 0, m.start()) + 1
                found.append((family, n, lines[n - 1].strip() if n <= len(lines) else ""))
    found += [("output", text.count("\n", 0, m.start()) + 1, m.group(0))
              for m in OUTPUT.finditer(text)]
    return found


def _allowed(path: str, line: str) -> bool:
    return any(path == f and fragment in line for (f, fragment) in EXCEPTIONS)


def test_no_kind_table_in_the_browser():
    paths = [p for p in sorted(FRONTEND.rglob("*.ts*"))
             if "/api/" not in str(p) and ".test." not in p.name and p.suffix in {".ts", ".tsx"}]
    assert len(paths) > 100
    found = {}
    for p in paths:
        rel = str(p.relative_to(ROOT))
        for family, n, line in _hits(p.read_text()):
            if not _allowed(rel, line):
                found.setdefault(rel, []).append(f"{family}:{n}: {line[:80]}")
    assert found == {}


PLANTED = [
    'const X = { awsbatch: "AWS Batch", ssh: "SSH" };',
    'export const LIVE = new Set(["queued", "launching", "running"]);',
    'if (phase === "succeeded") return 1;',
    'const bad = ["failed", "lost"].includes(run.phase);',
    'switch (p) { case "cancelled": return 1; }',
    'const KIND: Record<string, string> = {\n  awsbatch: "AWS Batch",\n  azurebatch: "Azure",\n};',
    'if (r.runner !== "local") go();',
    'export const PHASES = [\n  "queued", "launching", "running", "succeeded",\n] as const;\n'
    'export const colourOf: Record<Phase, string> = {\n  queued: "a",\n  running: "b",\n};',
]


def test_every_planted_shape_is_caught():
    for planted in PLANTED:
        assert _hits(planted), planted
