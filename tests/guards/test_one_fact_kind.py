"""Nothing outside the fact-kind classes branches on a measured-fact kind (audit 4, X15): the
kinds were tested by name in about ten files, so a new kind silently took a number's path."""

import ast

from comeni_core.declared.measurement import MeasurementKind
from support.paths import ROOT

OWNERS = {"packages/comeni-core/src/comeni_core/declared/fact_kinds.py",
          "packages/comeni-core/src/comeni_core/declared/measurement.py"}
"""The classes, and the enum's own module (which declares the members)."""
EXCEPTIONS: dict[tuple[str, str], str] = {
    ("packages/mendel-resolver/src/mendel_resolver/layers.py", "_check_groups"):
        "a join names the kind it needs (`Join.BY_KEY` a key, `Join.BY_REF` another row's "
        "sample): the join's own declaration, checked against the fact",
}
VALUES = {k.value for k in MeasurementKind}


def _flagged(node: ast.AST) -> bool:
    if isinstance(node, ast.Attribute) and getattr(node.value, "id", "") == "MeasurementKind":
        return True
    if not isinstance(node, ast.Compare):
        return False
    sides = [node.left, *node.comparators]
    kinded = any(isinstance(s, ast.Attribute) and s.attr == "value"
                 and getattr(s.value, "attr", "") == "kind" for s in sides)
    return kinded and any(isinstance(s, ast.Constant) and s.value in VALUES for s in sides)


def _sites(path) -> set[tuple[str, int]]:
    """`(function, line)` for each branch on a kind, by the innermost function holding it."""
    found = set()

    def visit(node: ast.AST, function: str) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        if _flagged(node):
            found.add((function, node.lineno))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(path.read_text()), "<module>")
    return found


def test_no_module_branches_on_a_fact_kind():
    paths = [*sorted((ROOT / "packages").glob("*/src/**/*.py")),
             *sorted((ROOT / "tools").glob("*.py"))]
    assert len(paths) > 100
    found = {}
    for p in paths:
        rel = str(p.relative_to(ROOT))
        if rel in OWNERS:
            continue
        for function, line in _sites(p):
            if (rel, function) not in EXCEPTIONS:
                found.setdefault(f"{rel}:{function}", set()).add(line)
    assert {k: sorted(v) for k, v in found.items()} == {}
