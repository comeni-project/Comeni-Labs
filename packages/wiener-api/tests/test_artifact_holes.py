"""Wiener reads an artifact's pipeline through one loader (audit 4, X17): a second `_pipeline`
further down `artifacts.py` replaced the first without a word, and the projection and the report
route read the file their own ways."""

import ast

from support.paths import ROOT

API = ROOT / "packages/wiener-api/src/wiener_api"
OWNER = API / "services/artifacts.py"


def test_only_the_artifacts_module_reads_a_pipeline_file():
    sources = sorted(API.rglob("*.py"))
    assert OWNER in sources
    spelled = [f"{p.relative_to(ROOT)}:{n.lineno}" for p in sources if p != OWNER
               for n in ast.walk(ast.parse(p.read_text()))
               if isinstance(n, ast.Constant) and n.value == "pipeline.yml"]
    assert spelled == []
    owner = ast.parse(OWNER.read_text())
    assert [n.name for n in owner.body if isinstance(n, ast.FunctionDef)].count("pipeline_of") == 1
