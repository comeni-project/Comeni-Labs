"""One measured fact."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from comeni_core.spell.marks import HumanParamValue


class Fact(BaseModel):
    """One thing measured on one sample or reference."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    measurement: str = Field(min_length=1, max_length=128)
    value: HumanParamValue | None = None
    coverage: Literal["head", "all"] | None = None
    pieces: list[str] = []
    """The inspector pieces that measured it, so the pipeline file says which answered."""
