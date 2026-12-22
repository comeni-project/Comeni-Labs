"""A `when` condition is read once into one typed expectation (audit 4, X2)."""

import pytest
from comeni_core.declared.fact_kinds import EnumKind, IntegerKind
from comeni_core.logic.condition import (
    EXPECTATIONS,
    MISSING,
    Absent,
    Compare,
    ConditionError,
    Equals,
    In,
    Not,
    PredicateError,
    Present,
    expectation,
)
from comeni_core.plan.at_run import AtRunCondition, AtRunTest

SHAPES = [("absent", Absent), ("present", Present), ({"not": "a"}, Not), ({"in": ["a"]}, In),
          (">= 70", Compare), ("< beta", Compare), ("fast", Equals), (True, Equals), (3, Equals),
          ("alignment.cram", Equals)]
VALID = [raw for raw, _ in SHAPES if raw != "< beta"]


@pytest.mark.parametrize(("raw", "owner"), SHAPES)
def test_each_shape_is_claimed_by_exactly_one_class(raw, owner):
    assert [cls for cls in EXPECTATIONS if cls.claims(raw)] == [owner]


@pytest.mark.parametrize("raw", [{"not": "a", "in": ["b"]}, {"between": [1, 2]}])
def test_nothing_claims_a_mixed_mapping(raw):
    assert not any(cls.claims(raw) for cls in EXPECTATIONS)
    with pytest.raises(ConditionError, match="MD0305"):
        expectation(raw)


def test_not_with_a_list_is_refused():
    with pytest.raises(ConditionError, match="MD0305"):
        expectation({"not": ["a", "b"]})


def test_a_decimal_boundary_compares_an_integer():
    """Review focus 1: `">= 70.0"` on a whole-number fact crashed the build."""
    parsed = expectation(">= 70.0")
    assert parsed.holds(100) is True and parsed.holds(69) is False
    assert parsed.at_run("n") == AtRunCondition(fact="n", test=AtRunTest.GE, operand=[70.0])


def test_a_comparison_needs_a_number():
    with pytest.raises(ConditionError, match="MD0350"):
        expectation("< beta")


def test_a_comparison_refuses_a_text_value():
    with pytest.raises(PredicateError, match="MD0350"):
        expectation("< 70").holds("x")


def test_an_expectation_is_returned_unchanged():
    parsed = expectation(">= 70")
    assert expectation(parsed) is parsed


@pytest.mark.parametrize("raw", VALID)
def test_the_source_is_kept_and_printed(raw):
    assert expectation(raw).source == raw and str(expectation(raw)) == str(raw)


def test_refusal_by_kind():
    assert expectation(">= 70.5").refusal(IntegerKind())
    assert "MD" not in expectation(">= 70").refusal(EnumKind())
    assert expectation(">= 70.0").refusal(IntegerKind()) is None


def test_missing_passes_only_absent():
    assert [type(expectation(raw)) for raw in VALID if expectation(raw).holds(MISSING)] == [Absent]


def test_presence_tests_say_so():
    assert {type(expectation(r)) for r in VALID if expectation(r).about_presence()} == {Absent,
                                                                                       Present}


SPELLED = [  # recorded from `condition_of` before it was removed (plan 1, Task 8)
    ("absent", {"fact": "f", "test": "absent"}),
    ("present", {"fact": "f", "test": "present"}),
    ({"not": "a"}, {"fact": "f", "test": "!=", "operand": ["a"]}),
    ({"in": ["a"]}, {"fact": "f", "test": "in", "operand": ["a"]}),
    (">= 70", {"fact": "f", "test": ">=", "operand": [70.0]}),
    ("fast", {"fact": "f", "test": "==", "operand": ["fast"]}),
    (True, {"fact": "f", "test": "==", "operand": [True]}),
    (3, {"fact": "f", "test": "==", "operand": [3]}),
    ("alignment.cram", {"fact": "f", "test": "==", "operand": ["alignment.cram"]}),
    ("< 70.5", {"fact": "f", "test": "<", "operand": [70.5]}),
]


@pytest.mark.parametrize(("raw", "spelled"), SPELLED)
def test_at_run_is_todays_spelling(raw, spelled):
    assert expectation(raw).at_run("f").model_dump(mode="json") == spelled
