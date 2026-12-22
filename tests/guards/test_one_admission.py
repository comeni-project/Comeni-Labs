"""Submit, preview and launch admit a run through `services.admission` only (audit 4, X18): each
checked its own subset inline, so they disagreed about the same values."""

import ast

from support.paths import ROOT

API = ROOT / "packages/wiener-api/src/wiener_api"
INLINE = {"declared_holes", "optional_holes", "paths_outside", "unreadable", "cloud_patterns",
          "changed", "unplaceable"}
ENTRIES = [(API / "routes/runs.py", "submit"), (API / "routes/runners.py", "preview_copies"),
           (API / "services/launcher.py", "_prepared")]


def _called(path, function: str) -> set[str]:
    tree = ast.parse(path.read_text())
    [body] = [n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == function]
    return {getattr(c.func, "attr", getattr(c.func, "id", "")) for c in ast.walk(body)
            if isinstance(c, ast.Call)}


def test_no_entry_point_checks_a_run_itself():
    found = {f"{path.name}:{function}": sorted(_called(path, function) & INLINE)
             for path, function in ENTRIES}
    assert all(_called(path, function) for path, function in ENTRIES)
    assert found == {key: [] for key in found}
