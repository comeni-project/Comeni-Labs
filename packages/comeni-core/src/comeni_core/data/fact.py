"""One measured fact: **the one class** for what a measurer found in one sample or reference
(audit 3, I7). A decision about the analysis's facts is another thing (`FactDecision`), and so is
the wire to the measuring process (`comeni_inspect.wire`), which this is read from."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from comeni_core.spell.marks import HumanParamValue


class Fact(BaseModel):
    """One thing measured on one sample or reference."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    measurement: str = Field(min_length=1, max_length=128)
    value: HumanParamValue | None = None
    undetermined: str | None = Field(default=None, exclude_if=lambda why: why is None)
    """Why there is no value, where the measurer could not tell."""
    evidence: dict = Field(default_factory=dict, exclude=True)
    """What the measurer read to say so, such as how many records. **Never stored or sent**: it is
    not the fact, and may say more about a file than the fact does."""
    coverage: Literal["head", "all"] | None = None
    pieces: list[str] = []
    """The inspector pieces that measured it, so the pipeline file says which answered."""
