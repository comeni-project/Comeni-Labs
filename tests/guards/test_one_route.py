"""What a route can do is asked of its class (`comeni_core.spell.routes.route`), never by
comparing a setting's `via` to a member (audit 4, X15)."""

import ast

from support.paths import ROOT

OWNER = "packages/comeni-core/src/comeni_core/spell/routes.py"
EMIT = "packages/mendel-compiler/src/mendel_compiler/emit.py"
EXCEPTIONS: dict[tuple[str, str], str] = {
    (EMIT, "_ext_scope"): "gathers the `ext` settings for the `ext` lines it writes",
    (EMIT, "_directive_scope"): "gathers the directive settings for the directive lines it writes",
}


def _compares_a_route(node: ast.AST) -> bool:
    if not isinstance(node, ast.Compare) or not any(
            isinstance(o, ast.Is | ast.IsNot | ast.Eq | ast.NotEq) for o in node.ops):
        return False
    return any(isinstance(s, ast.Attribute) and isinstance(s.value, ast.Name)
               and s.value.id == "Via" for s in [node.left, *node.comparators])


def _sites(path):
    found = set()

    def visit(node, function):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            function = node.name
        if _compares_a_route(node):
            found.add((function, node.lineno))
        for child in ast.iter_child_nodes(node):
            visit(child, function)

    visit(ast.parse(path.read_text()), "<module>")
    return found


def test_no_module_asks_a_question_of_via():
    paths = sorted((ROOT / "packages").glob("*/src/**/*.py"))
    assert len(paths) > 100
    found = {}
    for p in paths:
        rel = str(p.relative_to(ROOT))
        if rel == OWNER:
            continue
        for function, line in _sites(p):
            if (rel, function) not in EXCEPTIONS:
                found.setdefault(f"{rel}:{function}", []).append(line)
    assert {k: sorted(v) for k, v in found.items()} == {}
