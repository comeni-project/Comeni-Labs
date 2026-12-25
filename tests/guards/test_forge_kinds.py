"""What a forge piece kind is and does is its class's (`mendel_forge.pieces`), its proof's
(`workshop/proofs.py`) or its CLI shape's (audit 4, X15): the provers, the CLI, the service and
the forge work each compared a piece's kind, and the service read `data.get("by")` itself."""

import ast

from support.paths import ROOT

FORGE = ROOT / "packages/mendel-forge/src/mendel_forge"
API = ROOT / "packages/mendel-api/src/mendel_api/services/forge"
OWNERS = {FORGE / "workshop/proofs.py"}
KIND_WORDS = {"tool", "codec", "format", "code_measurer"}


def _flagged(node: ast.AST) -> bool:
    if isinstance(node, ast.Compare):
        sides = [node.left, *node.comparators]
        if any(isinstance(s, ast.Attribute) and isinstance(s.value, ast.Name)
               and s.value.id == "KindName" for s in sides):
            return True
        kinds = any(isinstance(s, ast.Attribute) and s.attr == "kind" for s in sides)
        return kinds and any(isinstance(s, ast.Constant) and s.value in KIND_WORDS for s in sides)
    return (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "get"
            and bool(node.args) and getattr(node.args[0], "value", None) == "by")


def _sites(text: str) -> list[int]:
    return sorted(n.lineno for n in ast.walk(ast.parse(text)) if _flagged(n))


def test_no_module_asks_a_piece_kind_by_hand():
    paths = [p for root in (FORGE, API) for p in sorted(root.rglob("*.py"))
             if p not in OWNERS and FORGE / "pieces" not in p.parents]
    assert len(paths) > 20
    found = {str(p.relative_to(ROOT)): _sites(p.read_text()) for p in paths}
    assert {k: v for k, v in found.items() if v} == {}
