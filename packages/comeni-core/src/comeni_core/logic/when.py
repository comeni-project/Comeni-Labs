"""Evaluate rule predicates consistently at validation and resolution time.

Predicates support equality, ordered comparisons, membership, negation, and explicit presence or
absence. Rules (a resolver `Premise`) and contracts (#460) both call it: a fact is anything with
a `value`, so the evaluator depends on neither.
"""

from collections.abc import Mapping
from typing import Any, Protocol

from comeni_core.logic.condition import ABSENT, PRESENT, PredicateError, When  # noqa: F401
from comeni_core.plan.tiers import Tier


class Fact(Protocol):
    """One fact a condition reads. Only its value matters here; provenance is the caller's."""

    @property
    def value(self) -> Any: ...








def tier_of_row(when: dict[str, Any]) -> Tier:
    """The tier a row's conditions earn (`When.tier`)."""
    return When.parse(when).tier()


def matches(when: dict[str, Any], facts: Mapping[str, Fact]) -> bool:
    """Whether every condition holds (`When.matches`): the one reading of a `when`."""
    return When.parse(when).matches(facts)
