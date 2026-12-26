"""A run's phase is written only by the projection, from the fold (audit 4, X6): the worker and
the launcher wrote `lost` and `launching` onto the row, so what replays the run disagreed."""

import ast

from support.paths import ROOT

API = ROOT / "packages/wiener-api/src/wiener_api"
OWNER = API / "services/projection.py"


def _writes_phase(node: ast.AST) -> bool:
    """`x.phase = …`, `setattr(x, "phase", …)`, or `phase=` given to an update (`.values`,
    `.update`, `model_copy`)."""
    if isinstance(node, ast.Attribute) and node.attr == "phase" and isinstance(node.ctx, ast.Store):
        return True
    if not isinstance(node, ast.Call):
        return False
    name = getattr(node.func, "id", getattr(node.func, "attr", ""))
    if name == "setattr" and len(node.args) > 1 and getattr(node.args[1], "value", None) == "phase":
        return True
    return name in {"values", "update"} and any(k.arg == "phase" for k in node.keywords)


def test_only_the_projection_writes_a_phase():
    sources = [p for p in sorted(API.rglob("*.py")) if p != OWNER]
    assert sources
    found = [f"{p.relative_to(ROOT)}:{n.lineno}" for p in sources
             for n in ast.walk(ast.parse(p.read_text())) if _writes_phase(n)]
    assert found == []
