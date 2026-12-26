"""Serializable facts and provenance used to explain a decision.

The model is independent of both intermediate and published pipeline representations so they can
share it without an import cycle. ``PremiseOrigin`` describes evidence quality, while
``ValueSource`` describes who supplied a value.
"""

from pydantic import BaseModel, ConfigDict, Field

from comeni_core.plan.tiers import Coverage, PremiseOrigin
from comeni_core.spell.marks import ContractId, MeasurementId, ParamValue, PieceRef

REQUIRED_STATES = "required_states"
"""The goal's own fact: the states it wants each output in. A list by shape, not several samples'
values, so a test on it keeps its plain meaning."""

GOAL_FACTS: frozenset[str] = frozenset({REQUIRED_STATES})
"""The facts a goal supplies to a rule's `when`, rather than any measurement: **the one list**
the matcher, the rule validator and the premises read (audit 4, X16)."""


class PremiseRecord(BaseModel):
    """One fact used by a decision, including its evidence quality and measurer.

    Keeping the value and origin in one record prevents the mismatched key sets possible with
    parallel mappings.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: MeasurementId
    value: ParamValue | list[ParamValue]
    origin: PremiseOrigin
    by: ContractId | None = Field(default=None, exclude_if=lambda by: by is None)
    """The profiling contract that measured the fact, when one did."""
    pieces: list[PieceRef] = Field(default_factory=list, exclude_if=lambda pieces: not pieces)
    """The inspector pieces that measured the fact, omitted when empty."""
    coverage: Coverage | None = Field(default=None, exclude_if=lambda coverage: coverage is None)
    """How much of the data it was measured on, when a measurer read it (#465)."""
    measured: ParamValue | list[ParamValue] | None = Field(
        default=None, exclude_if=lambda measured: measured is None)
    """What the data measured, when the value was said otherwise (#510)."""

    @property
    def contradicted(self) -> bool:
        """A said value the data measures otherwise: a decision on it needs review (#510)."""
        return self.measured is not None

    def prose(self) -> str:
        """Render the fact, evidence quality, and optional measurer for a reviewer."""
        if self.value is None:
            # A fact nothing settled has no value to state (issue 496): "is None" is Python.
            return f"{self.id} is not known yet"
        said = f"{self.id} is {self.value}, {_ORIGIN_PROSE[self.origin]}"
        if self.contradicted:
            # Both, never the said value as a fact about the data (#510).
            return f"{said}; the data measures {self.measured}"
        if self.coverage == "head" and self.origin is PremiseOrigin.MEASURED:
            said += " on part of the data"
        measurer = " + ".join(self.pieces) if self.pieces else self.by
        if measurer and self.origin is PremiseOrigin.MEASURED:
            return f"{said} by {measurer}"
        return said


_ORIGIN_PROSE = {
    PremiseOrigin.MEASURED: "measured",
    PremiseOrigin.MODEL_READ: "read by AI",
    PremiseOrigin.ASSERTED: "asserted, not measured",
    PremiseOrigin.GOAL: "declared in the goal",
    PremiseOrigin.DERIVED: "inferred — nothing measured it",
    PremiseOrigin.UNMEASURED: "not measured",
}
"""A total mapping so every new origin requires explicit reader-facing prose."""
