"""One test on one fact, read once into a typed object: the one parser of a `when` condition.

A rule's `when` and a contract's conditions were read by about ten parsers that disagreed: a
condition the validator accepted crashed the build, and `"< beta"` got three answers (audit 4,
X2). Here a condition is read once, at load, into an `Expectation`: one class per test, each
claiming only its own shape (`claims`), listed in `EXPECTATIONS`. Exactly one class claims a valid
condition; none claims a malformed one, which is refused with a coded reason.

Every reader asks the object: whether it holds for a value, what it is at run time, which
numbers it cuts a line at, and what it says in words. It keeps the text as written (`source`), so
a file saves back exactly what it loaded and no digest moves.
"""

import operator
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

from pydantic_core import core_schema

from comeni_core.diagnostics import coded
from comeni_core.goal.premise import GOAL_FACTS
from comeni_core.plan.at_run import AtRunCondition, AtRunTest
from comeni_core.plan.tiers import Tier
from comeni_core.spell.marks import ParamValue

if TYPE_CHECKING:
    from comeni_core.declared.fact_kinds import FactKind


class Fact(Protocol):
    """One fact a condition reads. Only its value matters here; provenance is the caller's."""

    @property
    def value(self) -> Any: ...


class PredicateError(ValueError):
    """A condition could not be evaluated. Always a defect in the rule, never in the data."""


class ConditionError(PredicateError):
    """A condition could not be read: refused when its file loads."""


class _Missing:
    """The fact has no value: undetermined, or a samplesheet cell left blank."""

    def __repr__(self) -> str:
        return "MISSING"


MISSING = _Missing()

ABSENT = "absent"
PRESENT = "present"

_OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt,
        "==": operator.eq, "!=": operator.ne}
"""The comparison operators: **the one table**, here."""


def _number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


class Expectation(ABC):
    source: Any
    """The condition as written: what it is printed and saved back as."""

    @classmethod
    @abstractmethod
    def claims(cls, raw: object) -> bool:
        """This shape is this class's. The claims are disjoint: at most one class claims."""

    @classmethod
    @abstractmethod
    def read(cls, raw: object) -> "Expectation":
        """The condition, read; called only after `claims`. Raises `ConditionError`."""

    @abstractmethod
    def holds(self, actual: object) -> bool:
        """Whether the condition holds for `actual`, which is `MISSING` for a fact with no value."""

    @abstractmethod
    def at_run(self, fact: str) -> AtRunCondition:
        """The condition as the pipeline tests it while it runs."""

    def positive(self) -> bool:
        """It tests the data (a tier-3 row), rather than the data's absence."""
        return True

    def about_presence(self) -> bool:
        """It asks only whether the fact has a value (`present`, `absent`)."""
        return False

    def literals(self) -> list:
        """The values it names."""
        return []

    def one_value(self) -> bool:
        """It asks for exactly one value (equality)."""
        return False

    def cuts(self) -> list[float]:
        """Where it divides an ordered line of values."""
        return [float(v) for v in self.literals() if _number(v)]

    def probes(self) -> list:
        """Values worth trying for it."""
        return self.literals()

    def refusal(self, kind: "FactKind") -> str | None:
        """Why it cannot test a fact of `kind`, uncoded; `None` when it can."""
        return None

    def words(self) -> str:
        return str(self.source)

    def shown(self) -> str:
        """What it asks of the value, in a few words: `true`, `one of a, b`, `not x`."""
        return str(self.source)

    def as_type(self) -> str:
        """It as a test on the type connected to an input: ` as x`, ` as one of …`, ` not as x`."""
        return f" as {self.source}"

    def __str__(self) -> str:
        return str(self.source)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.source!r})"

    def __eq__(self, other: object) -> bool:
        return type(other) is type(self) and other.source == self.source

    def __hash__(self) -> int:
        return hash((type(self).__name__, repr(self.source)))


class _Word(Expectation):
    word: ClassVar[str]

    def __init__(self) -> None:
        self.source = self.word

    @classmethod
    def claims(cls, raw):
        return isinstance(raw, str) and raw == cls.word

    @classmethod
    def read(cls, raw):
        return cls()

    def about_presence(self):
        return True

    def words(self):
        return f"is {self.word}"


class Absent(_Word):
    """The fact has no value."""

    word = ABSENT

    def holds(self, actual):
        return actual is MISSING

    def at_run(self, fact):
        return AtRunCondition(fact=fact, test=AtRunTest.ABSENT)

    def positive(self):
        return False


class Present(_Word):
    """The fact has a value."""

    word = PRESENT

    def holds(self, actual):
        return actual is not MISSING

    def at_run(self, fact):
        return AtRunCondition(fact=fact, test=AtRunTest.PRESENT)


class Not(Expectation):
    """`{not: x}`: the fact has a value, and it is not `x`."""

    def __init__(self, source: dict) -> None:
        self.source = source
        self.value = source["not"]

    @classmethod
    def claims(cls, raw):
        return isinstance(raw, dict) and set(raw) == {"not"}

    @classmethod
    def read(cls, raw):
        if isinstance(raw["not"], list | dict):
            raise ConditionError(coded(
                "MD0305", f"`{{not: {raw['not']!r}}}` tests `not` with a list, which tests one "
                "value and so always matches. List the values it may take with `in`."))
        return cls(raw)

    def holds(self, actual):
        return actual is not MISSING and actual != self.value

    def at_run(self, fact):
        return AtRunCondition(fact=fact, test=AtRunTest.NE, operand=[self.value])

    def literals(self):
        return [self.value]

    def words(self):
        return f"is not {self.value}"

    def shown(self):
        return f"not {self.value}"

    def as_type(self):
        return f" not as {self.value}"


class In(Expectation):
    """`{in: [a, b]}`: the fact's value is one of these."""

    def __init__(self, source: dict) -> None:
        self.source = source
        self.values = list(source["in"])

    @classmethod
    def claims(cls, raw):
        return isinstance(raw, dict) and set(raw) == {"in"}

    @classmethod
    def read(cls, raw):
        if not isinstance(raw["in"], list):
            raise ConditionError(coded(
                "MD0305", f"`{{in: {raw['in']!r}}}` is not a list: write `{{in: [<value>, …]}}`"))
        return cls(raw)

    def holds(self, actual):
        return actual is not MISSING and actual in self.values

    def at_run(self, fact):
        return AtRunCondition(fact=fact, test=AtRunTest.IN, operand=list(self.values))

    def literals(self):
        return list(self.values)

    def words(self):
        return f"is one of {', '.join(map(str, self.values))}"

    def shown(self):
        return f"one of {', '.join(map(str, self.values))}"

    def as_type(self):
        return f" as one of {', '.join(map(str, self.values))}"


class Compare(Expectation):
    """`">= 70"`: the fact's value, a number, compared with a number."""

    def __init__(self, source: str, op: str, literal: float) -> None:
        self.source, self.op, self.literal = source, op, literal

    @classmethod
    def claims(cls, raw):
        return isinstance(raw, str) and raw.partition(" ")[0] in _OPS

    @classmethod
    def read(cls, raw):
        op, _, rest = raw.partition(" ")
        try:
            literal = float(rest)
        except ValueError:
            raise ConditionError(coded(
                "MD0350", f"{raw!r} looks like a comparison, but {rest!r} is not a number: "
                "compare a number, or test a value with equality or `{in: [...]}`")) from None
        return cls(raw, op, literal)

    def holds(self, actual):
        if actual is MISSING:
            return False
        if not _number(actual):
            raise PredicateError(coded(
                "MD0350", f"{self.source!r} compares a number, and the fact is {actual!r}"))
        return _OPS[self.op](actual, self.literal)

    def at_run(self, fact):
        return AtRunCondition(fact=fact, test=AtRunTest(self.op), operand=[self.literal])

    def literals(self):
        return [self.literal]

    def probes(self):
        whole = int(self.literal) if float(self.literal).is_integer() else self.literal
        return [whole - 1, whole, whole + 1]

    def refusal(self, kind):
        if not kind.ordered:
            return (f"{self.source!r} compares, and a {kind.kind} fact has no order: test it "
                    "with equality or `{in: [...]}`")
        if kind.whole and not float(self.literal).is_integer():
            return (f"the fact is an integer, so {self.source!r} names a boundary no value can "
                    "sit on — write a whole number")
        return None


class Equals(Expectation):
    """A value: the fact's value is exactly this."""

    def one_value(self):
        return True

    def __init__(self, source: object) -> None:
        self.source = source

    @classmethod
    def claims(cls, raw):
        if isinstance(raw, dict | list) or raw is None:
            return False
        return not any(other.claims(raw) for other in (Absent, Present, Compare))

    @classmethod
    def read(cls, raw):
        return cls(raw)

    def holds(self, actual):
        return actual is not MISSING and actual == self.source

    def at_run(self, fact):
        return AtRunCondition(fact=fact, test=AtRunTest.EQ, operand=[self.source])

    def literals(self):
        return [self.source]

    def words(self):
        return f"is {self.shown()}"

    def shown(self):
        return {True: "true", False: "false"}.get(self.source, str(self.source)) \
            if isinstance(self.source, bool) else str(self.source)


EXPECTATIONS: tuple[type[Expectation], ...] = (Absent, Present, Not, In, Compare, Equals)


def expectation(raw: object) -> "Expectation":
    """`raw` read as the one class that claims it; an `Expectation` is returned as it is."""
    if isinstance(raw, Expectation):
        return raw
    claimed = [cls for cls in EXPECTATIONS if cls.claims(raw)]
    if not claimed:
        raise ConditionError(coded(
            "MD0305", f"{raw!r} is not a condition. A condition is a value, `absent`, "
            "`present`, a comparison such as `\">= 70\"`, `{not: <value>}` or "
            "`{in: [<value>, …]}`"))
    assert len(claimed) == 1, f"{raw!r} is claimed by {claimed}: the claims must be disjoint"
    return claimed[0].read(raw)


_RAW = dict[str, ParamValue | dict[str, ParamValue | list[ParamValue]]]
"""A `when` as written in a file: what a `When` saves back as, and its schema."""


class When(Mapping[str, Expectation]):
    """A whole `when`: each fact's one expectation, in the order written. Immutable."""

    def __init__(self, items: Mapping[str, Expectation] | None = None) -> None:
        self._items: dict[str, Expectation] = dict(items or {})

    @classmethod
    def parse(cls, raw: "Mapping[str, object] | When | None") -> "When":
        """`raw` read once; a value already read is kept. A condition that cannot be read is
        refused naming its fact."""
        if isinstance(raw, When):
            return raw
        items = {}
        for fact, value in (raw or {}).items():
            try:
                items[str(fact)] = expectation(value)
            except ConditionError as refused:
                code, _, said = str(refused).partition(": ")
                raise ConditionError(f"{code}: {fact!r}: {said}") from None
        return cls(items)

    def __getitem__(self, fact: str) -> Expectation:
        return self._items[fact]

    def __iter__(self):
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def raw(self) -> dict:
        """The `when` as written, for saving: the same keys, in the same order."""
        return {fact: e.source for fact, e in self._items.items()}

    def extended(self, more: Mapping[str, object]) -> "When":
        return When({**self._items, **When.parse(more)._items})

    def facts(self) -> tuple[str, ...]:
        return tuple(self._items)

    def matches(self, facts: Mapping[str, Any]) -> bool:
        """Whether every condition holds for `facts` (anything with a `value`). A fact several
        samples hold differently has no one value to test (MD0312), unless it is the goal's."""
        for fact, test in self._items.items():
            known = facts.get(fact)
            if known is None:
                if not test.holds(MISSING):
                    return False
                continue
            actual = known.value
            if isinstance(actual, list) and fact not in GOAL_FACTS and not test.about_presence():
                raise PredicateError(coded(
                    "MD0312", f"{fact!r} is a cohort of {len(actual)} values and {test.source!r} "
                    "tests one. Reduce it first with a `derives:` aggregate — `aggregate: "
                    f"{{measurement: {fact}, over: study, using: max}}` — and test the derived "
                    "fact, so the file says which sample the rule meant."))
            if not test.holds(actual):
                return False
        return True

    def tier(self) -> Tier:
        """A row earns tier 3 only by testing a fact *positively*: `when: {}` is a catch-all
        and `{x: absent}` a convention about a gap, both tier 2's shape. `present` is a test on
        the data, so a row conditioned on it did tier-3 work."""
        positive = any(e.positive() for e in self._items.values())
        return Tier.DATA_PROFILED if positive else Tier.CONVENTION

    def at_run(self, *, prefix: str = "") -> list[AtRunCondition]:
        """The conditions on facts named under `prefix`, as the pipeline tests them, by fact."""
        return [e.at_run(fact[len(prefix):]) for fact, e in sorted(self._items.items())
                if fact.startswith(prefix)]

    def words(self) -> str:
        return ", ".join(f"{fact} {e.words()}" for fact, e in self._items.items())

    def __str__(self) -> str:
        return str(self.raw())

    def __repr__(self) -> str:
        return f"When({self.raw()!r})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, When):
            return self.raw() == other.raw()
        return isinstance(other, Mapping) and self.raw() == dict(other)

    def __hash__(self) -> int:
        return hash(repr(self))

    @classmethod
    def __get_pydantic_core_schema__(cls, source, handler):
        raw = handler.generate_schema(_RAW)
        return core_schema.json_or_python_schema(
            json_schema=core_schema.no_info_after_validator_function(cls.parse, raw),
            python_schema=core_schema.no_info_plain_validator_function(cls.parse),
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda when: when.raw(), return_schema=raw))

    @classmethod
    def __get_pydantic_json_schema__(cls, schema, handler):
        """The schema of the dict as written: a client sees no new type."""
        return handler(schema["json_schema"])
