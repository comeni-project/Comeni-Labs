"""One class per measured-fact kind (audit 4, X15): the kinds were branched on in about ten
files, with two value checks that worded the same refusal two ways."""

import pytest
from comeni_core.declared.contract import ParamDomain
from comeni_core.declared.fact_kinds import FACT_KINDS
from comeni_core.declared.measurement import (
    BadMeasurementValueError,
    Measurement,
    MeasurementKind,
    MeasurementRegistry,
)
from pydantic import ValidationError


def test_every_kind_has_one_class():
    assert set(FACT_KINDS) == set(MeasurementKind)
    assert all(cls.kind is kind for kind, cls in FACT_KINDS.items())


def test_ordered_kinds_are_the_numbers():
    assert {k for k, c in FACT_KINDS.items() if c.ordered} == {MeasurementKind.INTEGER,
                                                               MeasurementKind.NUMBER}


@pytest.mark.parametrize(("kind", "extra", "value", "said"), [
    ("enum", {"values": ["a", "b"]}, "x", "m accepts a, b, and 'x' is none of them"),
    ("boolean", {}, "yes", "m accepts a boolean"),
    ("number", {}, "3", "m accepts a number"),
    ("integer", {}, 1.5, "m accepts an integer"),
    ("integer", {"minimum": 1}, 0, "m has minimum 1, and 0 is below it"),
    ("number", {"maximum": 2.5}, 3, "m has maximum 2.5, and 3 is above it"),
])
def test_param_domain_and_measurement_check_give_one_answer(kind, extra, value, said):
    assert ParamDomain(kind=kind, **extra).refuse("m", value) == said
    registry = MeasurementRegistry(measurements={"m": Measurement(id="m", kind=kind, **extra)})
    with pytest.raises(BadMeasurementValueError) as refused:
        registry.check("m", value)
    assert str(refused.value) == said


@pytest.mark.parametrize("kind", ["key", "sample_ref"])
def test_a_row_only_kind_is_no_setting(kind):
    with pytest.raises(ValidationError):
        ParamDomain(kind=kind)


def test_every_kind_a_stub_can_name_has_a_python_type():
    """A key or sample measurement wrote `None | list[None] | None` into the stub."""
    from comeni_core.declared.fact_kinds import FACT_KINDS

    assert FACT_KINDS and all(k.python_type for k in FACT_KINDS.values() if not k.listed)
