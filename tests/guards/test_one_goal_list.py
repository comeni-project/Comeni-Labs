"""The facts a goal supplies to a rule's `when` are named once (audit 4, X16): `GOAL_SHAPED`,
`_GOAL_FACTS` and `_RESERVED` spelled the same list in two packages under three names."""

import ast

from support.paths import ROOT

OWNER = "packages/comeni-core/src/comeni_core/goal/premise.py"
EXCEPTIONS = {
    "packages/comeni-core/src/comeni_core/goal/asked.py": "the goal model's own field name",
    "packages/comeni-core/src/comeni_core/artifact/landed.py": "the goal parts not looked for",
}
FROZEN = "packages/mendel-api/src/mendel_api/migration_data/"


def test_the_goal_facts_are_named_once():
    from comeni_core.goal.premise import GOAL_FACTS, REQUIRED_STATES

    assert frozenset({REQUIRED_STATES}) == GOAL_FACTS
    hits = sorted({str(p.relative_to(ROOT)) for p in (ROOT / "packages").glob("*/src/**/*.py")
                   for n in ast.walk(ast.parse(p.read_text()))
                   if isinstance(n, ast.Constant) and n.value == "required_states"})
    assert OWNER in hits
    assert [h for h in hits if h != OWNER and h not in EXCEPTIONS
            and not h.startswith(FROZEN)] == []
