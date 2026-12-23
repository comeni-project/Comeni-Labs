"""What a kind of change does is its class's (`mendel_api.services.change_kinds`): nothing else
in mendel-api compares a change's kind (audit 4, X9). The browser and mendel-agent compare none
today, so the scan stays here."""

import ast
from typing import get_args

from mendel_authoring.payloads import ChangeKind
from support.paths import ROOT

API = ROOT / "packages/mendel-api/src/mendel_api"
OWNER = API / "services/change_kinds.py"
KINDS = set(get_args(ChangeKind))


def _compares_a_change_kind(node: ast.AST) -> bool:
    if not isinstance(node, ast.Compare):
        return False
    sides = [node.left, *node.comparators]
    if not any(isinstance(s, ast.Attribute) and s.attr == "kind" for s in sides) \
            and not any(isinstance(s, ast.Name) and s.id == "kind" for s in sides):
        return False
    words = {s.value for s in sides if isinstance(s, ast.Constant)}
    words |= {e.value for s in sides if isinstance(s, ast.Tuple | ast.Set | ast.List)
              for e in s.elts if isinstance(e, ast.Constant)}
    return bool(words & KINDS)


def test_no_module_compares_a_change_kind():
    paths = [p for p in sorted(API.rglob("*.py")) if p != OWNER]
    assert len(paths) > 30
    found = {str(p.relative_to(ROOT)): sorted(n.lineno for n in ast.walk(ast.parse(p.read_text()))
                                              if _compares_a_change_kind(n))
             for p in paths}
    assert {k: v for k, v in found.items() if v} == {}
