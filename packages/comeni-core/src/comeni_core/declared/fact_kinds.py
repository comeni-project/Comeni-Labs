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
    TEXT: ClassVar[str | None] = None
    """The pattern a samplesheet cell of this kind matches, where one says it."""

    def refuse(self, subject: str, value: object, *, values: Sequence[str] = (),
               minimum: float | None = None, maximum: float | None = None) -> str | None:
        """Why `value` is not a value of this kind for `subject`, or `None` when it is."""
        return None

    def cell_groovy(self, *, where: str, listed: str, values: Sequence[str],
                    minimum: float | None, maximum: float | None) -> str:
        """The Groovy that reads one samplesheet cell `c` as this kind, or stops the run naming
        `where`. `listed` is the declared values as Groovy literals."""
        raise NotImplementedError

    def example(self, values: Sequence[str], minimum: float | None) -> str:
        """A cell a test samplesheet may hold for this kind."""
        return values[0] if values else _shown(minimum if minimum is not None else 1)


def _shown(number: float) -> str:
    return str(int(number)) if float(number).is_integer() else str(number)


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


    reads: ClassVar[str]
    """The Groovy that reads a matching cell `c` as this kind's value."""
    what: ClassVar[str]

    def cell_groovy(self, *, where, listed, values, minimum, maximum):
        parsed = f"{self.reads} : error(\"{where}: '${{c}}' is not {self.what}\")"
        bounds = []
        if minimum is not None:
            bounds.append(f"x < {float(minimum)!r} ? error(\"{where}: '${{c}}' is below "
                          f"{_shown(minimum)}\")")
        if maximum is not None:
            bounds.append(f"x > {float(maximum)!r} ? error(\"{where}: '${{c}}' is above "
                          f"{_shown(maximum)}\")")
        if bounds:
            parsed = f"{{ -> def x = ({parsed}); " + " : ".join(bounds) + " : x }()"
        return parsed


class IntegerKind(_Ordered):
    kind = MeasurementKind.INTEGER
    whole = True
    noun = "an integer"
    python_type = "int"
    TEXT = "-?\\d+"
    reads = f"c ==~ /{TEXT}/ ? (c as long)"
    what = "a whole number"


class NumberKind(_Ordered):
    kind = MeasurementKind.NUMBER
    noun = "a number"
    python_type = "float"
    reads = "c.isBigDecimal() ? (c as BigDecimal)"
    what = "a number"


class BooleanKind(FactKind):
    kind = MeasurementKind.BOOLEAN
    python_type = "bool"

    def refuse(self, subject, value, *, values=(), minimum=None, maximum=None):
        return None if isinstance(value, bool) else f"{subject} accepts a boolean"

    def cell_groovy(self, *, where, listed, values, minimum, maximum):
        return (f"c == 'true' ? true : c == 'false' ? false : "
                f"error(\"{where}: '${{c}}' is not one of true, false\")")

    def example(self, values, minimum):
        return "true"


class EnumKind(FactKind):
    kind = MeasurementKind.ENUM
    python_type = "str"

    def refuse(self, subject, value, *, values=(), minimum=None, maximum=None):
        if value in values:
            return None
        return f"{subject} accepts {', '.join(values)}, and {value!r} is none of them"

    def cell_groovy(self, *, where, listed, values, minimum, maximum):
        return (f"c in [{listed}] ? c : error(\"{where}: '${{c}}' is not one of "
                f"{', '.join(values)}\")")


class _RowOnly(FactKind):
    row_only = True
    settable = False
    TEXT = "[A-Za-z0-9_.-]+"
    """A laboratory's identifier for a relation (#466): letters, digits and `_ . -` only."""

    def cell_groovy(self, *, where, listed, values, minimum, maximum):
        return (f"c ==~ /{self.TEXT}/ ? c : error(\"{where}: '${{c}}' is not a key: "
                "letters, digits and _ . - only\")")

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
