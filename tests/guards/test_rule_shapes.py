"""What a shape of input rule means is its class's (`constraints.RULE_SHAPES`), and the browser
reads it from the server (audit 4, X19): `constraints.py` switched on `GroupKind` in four places,
and the Step tab and the canvas worked rules out by their kind."""

import ast
import re

from support.paths import ROOT

CONSTRAINTS = ROOT / "packages/comeni-core/src/comeni_core/declared/constraints.py"
BROWSER = [ROOT / "frontend/src/analysis/build/OptionalInputs.tsx",
           ROOT / "frontend/src/build/living/LivingCanvas.tsx"]


def test_constraints_compare_no_group_kind():
    found = [n.lineno for n in ast.walk(ast.parse(CONSTRAINTS.read_text()))
             if isinstance(n, ast.Compare) and any(
                 isinstance(s, ast.Attribute) and isinstance(s.value, ast.Name)
                 and s.value.id == "GroupKind" for s in [n.left, *n.comparators])]
    assert found == []


def test_the_browser_compares_no_rule_kind():
    kind = re.compile(r"""\.kind\s*[!=]==\s*["'](requires|forbids|one_of|any_of|all_or_none)["']""")
    found = [f"{p.relative_to(ROOT)}:{n}" for p in BROWSER
             for n, line in enumerate(p.read_text().splitlines(), 1) if kind.search(line)]
    assert all(p.is_file() for p in BROWSER) and found == []
