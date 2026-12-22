"""A run's phase is written only by the projection, from the fold (audit 4, X6): the worker and
the launcher wrote `lost` and `launching` onto the row, so what replays the run disagreed."""

import ast

from support.paths import ROOT

API = ROOT / "packages/wiener-api/src/wiener_api"
OWNER = API / "services/projection.py"


def test_only_the_projection_writes_a_phase():
    sources = [p for p in sorted(API.rglob("*.py")) if p != OWNER]
    assert sources
    found = [f"{p.relative_to(ROOT)}:{n.lineno}" for p in sources
             for n in ast.walk(ast.parse(p.read_text()))
             if isinstance(n, ast.Attribute) and n.attr == "phase"
             and isinstance(n.ctx, ast.Store)]
    assert found == []
