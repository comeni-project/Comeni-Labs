"""A `when` condition is read only by `comeni_core.logic.condition` (audit 4, X2): about ten
readers parsed the same grammar their own way, so a condition the validator accepted crashed
the build and `"< beta"` got three answers."""

import ast

from support.paths import ROOT

OWNERS = {"packages/comeni-core/src/comeni_core/logic/condition.py",
          "packages/comeni-core/src/comeni_core/plan/at_run.py"}
"""The parser, and the run-time tests' own names (`AtRunTest`)."""
OPERATORS = {">=", "<=", ">", "<"}
EXCEPTIONS: dict[tuple[str, str], str] = {
    ("packages/mendel-resolver/src/mendel_resolver/resolve.py", "_resolve_once"):
        "a presence rule's answer (`then: absent`), a value, not a condition",
    ("packages/mendel-resolver/src/mendel_resolver/rules/validate.py", "_validate_rows"):
        "a presence rule's answer must be `present` or `absent`: a value, not a condition",
}


def _flagged(node: ast.AST) -> bool:
    if isinstance(node, ast.Dict | ast.Set | ast.Tuple | ast.Compare):
        parts = node.keys + node.values if isinstance(node, ast.Dict) else \
            node.elts if isinstance(node, ast.Set | ast.Tuple) else [node.left, *node.comparators]
        if any(isinstance(p, ast.Constant) and p.value in OPERATORS for p in parts if p):
            return True
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) \
            and node.slice.value in {"in", "not"}:
        return True
    if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "get" and node.args \
            and isinstance(node.args[0], ast.Constant) and node.args[0].value in {"in", "not"}:
        return True
    if isinstance(node, ast.Compare) and any(isinstance(o, ast.In | ast.NotIn) for o in node.ops) \
            and isinstance(node.left, ast.Constant) and node.left.value in {"in", "not"}:
        return True  # `"in" in value` (plan 1 review)
    if isinstance(node, ast.Compare):
        sides = [node.left, *node.comparators]
        names = {s.id for s in sides if isinstance(s, ast.Name)} | {
            e.id for s in sides if isinstance(s, ast.Tuple | ast.Set)
            for e in s.elts if isinstance(e, ast.Name)}
        if names & {"ABSENT", "PRESENT"}:
            return True  # `x == ABSENT`, the words imported
        words = {s.value for s in sides if isinstance(s, ast.Constant)} | {
            e.value for s in sides if isinstance(s, ast.Tuple | ast.Set)
            for e in s.elts if isinstance(e, ast.Constant)}
        return bool(words & {"absent", "present"})
    return False


def _sites(path) -> set[tuple[str, int]]:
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


def test_no_module_reads_a_condition_raw():
    paths = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(paths) > 100
    found = {}
    for p in paths:
        rel = str(p.relative_to(ROOT))
        if rel in OWNERS:
            continue
        for function, line in _sites(p):
            if (rel, function) not in EXCEPTIONS:
                found.setdefault(f"{rel}:{function}", []).append(line)
    assert {k: sorted(v) for k, v in found.items()} == {}
