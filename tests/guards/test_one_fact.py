"""A measured value has one class (audit 3, I7): `comeni_core.data.fact.Fact`.

A class holding a measurement and its value is a second description of a fact. The ones below are
other things, each for its reason; a new one is either one of those or uses `Fact`.
"""

import ast

from support.paths import ROOT

OTHER_THINGS = {
    "Fact": "comeni_core.data.fact: the one",
    "Measured": "a fact of the goal's profile, with who said it",
    "MeasuredEntry": "the same, on its way into a profile",
    "FactValue": "what a model is shown of a case, as the egress boundary declares it",
    "FactLine": "what the agent is told of the analysis's facts",
    "MeasuredFact": "a run's event: what a step measured for one sample, in the run's record",
    "MeasuredView": "a run's page line, beside the estimate the pipeline was built on",
}


def _classes_with_a_value() -> dict[str, str]:
    found = {}
    for path in (ROOT / "packages").glob("*/src/**/*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.ClassDef):
                continue
            fields = {item.target.id for item in node.body
                      if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)}
            if {"measurement", "value"} <= fields:
                found[node.name] = path.relative_to(ROOT / "packages").as_posix()
    return found


def test_a_measured_value_has_one_class():
    found = _classes_with_a_value()
    assert "Fact" in found
    assert {name: where for name, where in found.items() if name not in OTHER_THINGS} == {}
    assert set(OTHER_THINGS) <= set(found), "a class listed here is gone: take it off"
