"""Wiener's vocabularies, served (audit 4, X7): the browser reads each kind's words and tone
from here and keeps only the table from tone to colour."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from wiener_core.state import RunPhase, Tone

router = APIRouter(prefix="/api/wiener", tags=["kinds"])


class PhaseView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    phase: RunPhase
    words: str
    tone: Tone
    ended: bool


class WienerKinds(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    phases: list[PhaseView]


@router.get("/kinds", operation_id="readWienerKinds", summary="Wiener's kinds and their words")
def read_kinds() -> WienerKinds:
    return WienerKinds(phases=[PhaseView(phase=p, words=p.words, tone=p.tone, ended=p.ended)
                               for p in RunPhase])
