"""One class per kind of measured fact: what a value of that kind is, and how it is checked.

A measurement's kind (whole number, number, yes/no, one of a list, a key, another row's sample)
was branched on in about ten files: two value checks with different wording, two sets of the
ordered kinds, and readers that treated an unknown kind as a number (audit 4, X15). Here each
kind is a class, `FACT_KINDS` lists them, and every reader asks the kind.
"""

import math
from abc import ABC
from collections.abc import Mapping, Sequence
from typing import ClassVar

from comeni_core.declared.measurement import MeasurementKind


class _Overlay:
    """A value an extensible enum may gain from an overlay, which no row can name today: it
    equals nothing a row names, so `{not: x}` and `present` match it and equality does not."""

    def __repr__(self) -> str:
        return "a value an overlay adds"


OVERLAY_VALUE = _Overlay()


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
    listed: ClassVar[bool] = False
    """Its values are a declared list (an enum), which a table's rows must each cover."""
    fills: ClassVar[frozenset[MeasurementKind]] = frozenset()
    """The kinds of setting a fact of this kind may be given to as its value."""

    def refuse(self, subject: str, value: object, *, values: Sequence[str] = (),
               minimum: float | None = None, maximum: float | None = None) -> str | None:
        """Why `value` is not a value of this kind for `subject`, or `None` when it is."""
        return None

    def choices(self, values: Sequence[str]) -> list | None:
        """Every value it can take, when they are few and known (yes and no, a list); else
        `None`."""
        return None

    def points(self, cuts: Sequence[float], values: Sequence[str] | None,
               extensible: bool) -> list | None:
        """One value per case a rule table's tests can tell apart, given the numbers the tests
        name (`cuts`); `None` when the fact cannot be enumerated."""
        return None

    def bounded(self, points: list, minimum: float | None, maximum: float | None) -> list:
        """`points` within the declared bounds: a value no sample can have is no case."""
        return points

    def fits(self, domain: "FactKind") -> bool:
        """A fact of this kind may be the value of a setting of `domain`'s kind."""
        return domain.kind in self.fills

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

    def points(self, cuts, values, extensible):
        if not cuts:
            return [1]
        ordered = sorted(set(cuts))
        # Each cut, a point between neighbouring cuts, and one beyond each end: every interval
        # the comparisons define is tried once, and every boundary on both sides. A whole-number
        # fact has no point between adjacent integers, so none is invented there.
        if self.whole:
            between = [math.floor(a) + 1 for a, b in zip(ordered, ordered[1:], strict=False)
                       if math.floor(a) + 1 < b]
            ends = [math.ceil(ordered[0]) - 1, math.floor(ordered[-1]) + 1]
        else:
            between = [(a + b) / 2 for a, b in zip(ordered, ordered[1:], strict=False)]
            ends = [ordered[0] - 1, ordered[-1] + 1]
        return sorted({*ordered, *between, *ends})

    def bounded(self, points, minimum, maximum):
        low = minimum if minimum is not None else -math.inf
        high = maximum if maximum is not None else math.inf
        kept = [p for p in points if low <= p <= high] or [low if low > -math.inf else high]
        return sorted({int(p) for p in kept if float(p).is_integer()}) if self.whole else kept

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
    fills = frozenset({MeasurementKind.INTEGER, MeasurementKind.NUMBER})
    TEXT = "-?\\d+"
    reads = f"c ==~ /{TEXT}/ ? (c as long)"
    what = "a whole number"


class NumberKind(_Ordered):
    kind = MeasurementKind.NUMBER
    noun = "a number"
    python_type = "float"
    fills = frozenset({MeasurementKind.NUMBER})
    reads = "c.isBigDecimal() ? (c as BigDecimal)"
    what = "a number"


class BooleanKind(FactKind):
    kind = MeasurementKind.BOOLEAN
    python_type = "bool"
    fills = frozenset({MeasurementKind.BOOLEAN})

    def choices(self, values):
        return [True, False]

    def points(self, cuts, values, extensible):
        return [True, False]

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
    listed = True
    fills = frozenset({MeasurementKind.ENUM})

    def choices(self, values):
        return list(values) or None

    def points(self, cuts, values, extensible):
        if values is None:
            return None  # a derived fact of this kind declares no values to enumerate
        return [*values, *([OVERLAY_VALUE] if extensible else [])]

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
    python_type = "str"
    """An identifier, as the samplesheet carries it (plan 1 review: it was `None`)."""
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
