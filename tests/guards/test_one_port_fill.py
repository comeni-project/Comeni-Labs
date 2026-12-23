"""Whether an output fills an input is asked of the input's alternative (audit 4, X16): the
rule (the same type, and every state the input needs) was written by hand in ten places."""

import ast

from support.paths import ROOT

OWNER = "packages/comeni-core/src/comeni_core/declared/contract.py"
EXCEPTIONS: dict[tuple[str, str], str] = {
    ("packages/mendel-resolver/src/mendel_resolver/router.py", "raise_to"):
        "a state's strength against another's: which of two states is stronger, not filling",
}


def _mentions_state(node: ast.AST) -> bool:
    return "state" in ast.unparse(node)


def _a_states_field(node: ast.AST) -> bool:
    """`x.states`, `x.state`, or one wrapped in `set(...)` / `frozenset(...)`."""
    if isinstance(node, ast.Call) and getattr(node.func, "id", "") in {"set", "frozenset"} \
            and node.args:
        node = node.args[0]
    return isinstance(node, ast.Attribute) and node.attr in {"state", "states"}


def _flagged(node: ast.AST) -> bool:
    if isinstance(node, ast.Compare) and any(isinstance(o, ast.LtE | ast.GtE) for o in node.ops):
        sides = [node.left, *node.comparators]
        # Both sides naming states, or one a port's or output's states field: `a.states <= s[3]`
        # escaped the first rule (plan 1 review).
        return sum(_mentions_state(s) for s in sides) >= 2 or any(map(_a_states_field, sides))
    if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in {"issubset", "issuperset"}:
        return (_mentions_state(node.func.value) and any(_mentions_state(a) for a in node.args)
                or _a_states_field(node.func.value) or any(map(_a_states_field, node.args)))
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


def test_port_filling_is_asked_of_the_alternative():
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
