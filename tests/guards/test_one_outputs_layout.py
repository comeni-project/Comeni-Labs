"""The files a run publishes have one layout, `comeni_core.artifact.outputs` (audit 4, P3-1 #6):
the compiler wrote `decided/<step>.<setting>.tsv` and `*.measured.json`, Wiener and the report
read them back, and the resolver named the measuring modules, each spelling the paths itself."""

import ast

from support.paths import ROOT

OWNER = ROOT / "packages/comeni-core/src/comeni_core/artifact/outputs.py"
MARKS = ("decided/", "outdir}/decided", "comeni/measure/", ".measured.json")


def _sites(tree: ast.AST) -> list[int]:
    docstrings = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and id(node) not in docstrings and any(m in node.value for m in MARKS):
            found.append(node.lineno)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "split" \
                and getattr(node.func.value, "attr", "") == "rule" and node.args \
                and getattr(node.args[0], "value", None) == ":":
            found.append(node.lineno)
    return found


def test_only_the_layout_spells_a_published_path():
    sources = [p for p in sorted((ROOT / "packages").glob("*/src/**/*.py")) if p != OWNER]
    assert len(sources) > 100
    found = [f"{p.relative_to(ROOT)}:{n}" for p in sources
             for n in _sites(ast.parse(p.read_text()))]
    assert found == []
