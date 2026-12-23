"""Which run phases have ended is said once, by `wiener_core.state.RunPhase.ended` (audit 4, X7):
it was written out in nine places, and one copy missing `lost` kept a lost run "running"."""

import ast

from support.paths import ROOT

ENDED_WORDS = {"succeeded", "failed", "cancelled", "lost"}
MEMBERS = {"SUCCEEDED", "FAILED", "CANCELLED", "LOST"}
OWNER = "packages/wiener-core/src/wiener_core/state.py"
EXCEPTIONS: dict[str, str] = {
    "packages/mendel-forge/src/mendel_forge/runner.py":
        "mendel-forge does not depend on wiener-core, and the edge would pull in dag-core",
    "packages/mendel-api/src/mendel_api/services/forge/testing.py":
        "mendel-api does not depend on wiener-core, for the same reason",
}


def _ended_items(node: ast.AST) -> int:
    elts = node.elts if isinstance(node, ast.Set | ast.Tuple | ast.List) else (
        node.args[0].elts if isinstance(node, ast.Call) and getattr(node.func, "id", "")
        == "frozenset" and node.args and isinstance(node.args[0], ast.Set | ast.Tuple | ast.List)
        else [])
    named = set()
    for e in elts:
        if isinstance(e, ast.Constant) and e.value in ENDED_WORDS:
            named.add(e.value)
        elif isinstance(e, ast.Attribute) and e.attr == "value" \
                and isinstance(e.value, ast.Attribute) and e.value.attr in MEMBERS:
            named.add(e.value.attr.lower())  # `RunPhase.FAILED.value`
        elif isinstance(e, ast.Attribute) and e.attr in MEMBERS:
            named.add(e.attr.lower())
    return len(named)


def test_the_ended_set_is_written_once():
    paths = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(paths) > 100
    found = {}
    for p in paths:
        rel = str(p.relative_to(ROOT))
        if rel == OWNER or rel in EXCEPTIONS:
            continue
        for node in ast.walk(ast.parse(p.read_text())):
            if _ended_items(node) >= 3:
                found.setdefault(rel, []).append(node.lineno)
    assert {k: sorted(v) for k, v in found.items()} == {}
