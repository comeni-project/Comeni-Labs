"""One class per kind of measured fact: what a value of that kind is, and how it is checked.

A measurement's kind (whole number, number, yes/no, one of a list, a key, another row's sample)
was branched on in about ten files: two value checks with different wording, two sets of the
ordered kinds, and readers that treated an unknown kind as a number (audit 4, X15). Here each
kind is a class, `FACT_KINDS` lists them, and every reader asks the kind.
"""

from abc import ABC
from collections.abc import Mapping, Sequence
from typing import ClassVar

from comeni_core.declared.measurement import MeasurementKind


class FactKind(ABC):
    kind: ClassVar[MeasurementKind]
    ordered: ClassVar[bool] = False
    """`>=`-style comparisons are meaningful for its values."""
    whole: ClassVar[bool] = False
    """Its values are whole numbers."""
    row_only: ClassVar[bool] = False
    """Read from each samplesheet row, never measured or stated for the study."""
    refers_to_row: ClassVar[bool] = False
    """It names another row's sample."""
    settable: ClassVar[bool] = True
    """It may be a parameter's domain."""
    python_type: ClassVar[str | None] = None
    """The Python type a typed stub writes for it, or `None` for a kind with no one type."""

    def refuse(self, subject: str, value: object, *, values: Sequence[str] = (),
               minimum: float | None = None, maximum: float | None = None) -> str | None:
        """Why `value` is not a value of this kind for `subject`, or `None` when it is."""
        return None


class _Ordered(FactKind):
    ordered = True
    noun: ClassVar[str]

    def refuse(self, subject, value, *, values=(), minimum=None, maximum=None):
        if isinstance(value, bool) or not isinstance(value, int | float) \
                or (self.whole and not isinstance(value, int)):
            return f"{subject} accepts {self.noun}"
        if minimum is not None and value < minimum:
            return f"{subject} has minimum {minimum:g}, and {value!r} is below it"
        if maximum is not None and value > maximum:
            return f"{subject} has maximum {maximum:g}, and {value!r} is above it"
        return None


class IntegerKind(_Ordered):
    kind = MeasurementKind.INTEGER
    whole = True
    noun = "an integer"
    python_type = "int"


class NumberKind(_Ordered):
    kind = MeasurementKind.NUMBER
    noun = "a number"
    python_type = "float"


class BooleanKind(FactKind):
    kind = MeasurementKind.BOOLEAN
    python_type = "bool"

    def refuse(self, subject, value, *, values=(), minimum=None, maximum=None):
        return None if isinstance(value, bool) else f"{subject} accepts a boolean"


class EnumKind(FactKind):
    kind = MeasurementKind.ENUM
    python_type = "str"

    def refuse(self, subject, value, *, values=(), minimum=None, maximum=None):
        if value in values:
            return None
        return f"{subject} accepts {', '.join(values)}, and {value!r} is none of them"


class _RowOnly(FactKind):
    row_only = True
    settable = False

    def refuse(self, subject, value, *, values=(), minimum=None, maximum=None):
        # A laboratory's own identifiers (a patient's, say): the run reads them, never Mendel.
        return (f"{subject} is a key, read from each samplesheet row; it is never stated for the "
                "study")


class KeyKind(_RowOnly):
    kind = MeasurementKind.KEY


class SampleRefKind(_RowOnly):
    kind = MeasurementKind.SAMPLE_REF
    refers_to_row = True


FACT_KINDS: Mapping[MeasurementKind, FactKind] = {
    k.kind: k() for k in (IntegerKind, NumberKind, BooleanKind, EnumKind, KeyKind, SampleRefKind)}


def fact_kind(kind: MeasurementKind) -> FactKind:
    return FACT_KINDS[MeasurementKind(kind)]
