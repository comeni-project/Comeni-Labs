"""Wiener's vocabularies, served (audit 4, X7): the browser reads each kind's words and tone
from here and keeps only the table from tone to colour."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from wiener_core.state import RunPhase, Tone

from wiener_api.outputs import OTHER, OUTPUT_KINDS
from wiener_api.runners import KINDS
from wiener_api.sources import SOURCE_KINDS

router = APIRouter(prefix="/api/wiener", tags=["kinds"])


class PhaseView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    phase: RunPhase
    words: str
    tone: Tone
    ended: bool


class RunnerKindView(BaseModel):
    """A kind of place to run, as the settings form offers it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: str
    label: str
    says: str
    remote: bool
    fields: list[str]
    """The settings it takes, in order; each is a `runner.<name>` field of the catalogue."""


class SourceKindView(BaseModel):
    """A kind of cloud data, as the settings form offers it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: str
    label: str
    says: str
    fields: list[str]
    """The settings it takes, in order; each is a `source.<name>` field of the catalogue."""


class OutputKindView(BaseModel):
    """A kind of published file, as the Outputs tab files it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: str
    label: str
    plural: str
    result: bool
    """It is what the pipeline made, not a record of how it ran."""
    feeds: bool
    """It is data a later step may read."""


class WienerKinds(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    phases: list[PhaseView]
    runners: list[RunnerKindView]
    sources: list[SourceKindView]
    outputs: list[OutputKindView]


@router.get("/kinds", operation_id="readWienerKinds", summary="Wiener's kinds and their words")
def read_kinds() -> WienerKinds:
    return WienerKinds(
        phases=[PhaseView(phase=p, words=p.words, tone=p.tone, ended=p.ended) for p in RunPhase],
        runners=[RunnerKindView(kind=k, label=kind.runner.kind_label, says=kind.runner.says,
                                remote=kind.runner.remote, fields=list(kind.fields))
                 for k, kind in KINDS.items()],
        sources=[SourceKindView(kind=k, label=kind.source.kind_label, says=kind.source.says,
                                fields=list(kind.fields))
                 for k, kind in SOURCE_KINDS.items()],
        outputs=[OutputKindView(kind=k.kind, label=k.label, plural=k.plural, result=k.result,
                                feeds=k.feeds) for k in (*OUTPUT_KINDS, OTHER)])
