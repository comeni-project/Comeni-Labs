"""What a run may be given is decided in `services.admission` only (audit 4, X18): submit, the
copies preview and launch each checked their own subset inline, and then each built its own
request, so the three disagreed about the same values."""

import ast

from support.paths import ROOT

API = ROOT / "packages/wiener-api/src/wiener_api"
OWNER = API / "services/admission.py"
CHECKS = {"paths_outside", "unplaceable", "unreadable", "changed"}
"""The rules a check applies; called only by the checks."""


def _calls(tree: ast.AST) -> list[tuple[int, str]]:
    return [(c.lineno, getattr(c.func, "attr", getattr(c.func, "id", "")))
            for c in ast.walk(tree) if isinstance(c, ast.Call)]


def test_no_module_checks_a_run_or_builds_a_request_itself():
    sources = [p for p in sorted(API.rglob("*.py")) if p != OWNER]
    assert len(sources) > 20
    found = [f"{p.relative_to(ROOT)}:{n} {name}" for p in sources
             for n, name in _calls(ast.parse(p.read_text()))
             if name in CHECKS or name == "AdmissionRequest"]
    assert found == []
