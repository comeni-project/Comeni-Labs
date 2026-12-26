"""The builder's reference reads beside the chat (#463): the types a goal may name, a fact's
history and the session's model calls. Data, not the agent: the chat and what a person does
beside it are the agent's routes (`agent/routes/authoring_chat.py`), composed into the same app.

**Included before the agent's routes**: `/vocabulary` would otherwise be read as a session id by
`GET /{session_id}`.
"""

from datetime import datetime
from typing import Literal

from comeni_core.declared.measurement import Measurement
from comeni_core.spell.marks import HumanParamValue
from fastapi import APIRouter, HTTPException
from mendel_authoring.decisions import ActorKind
from pydantic import BaseModel, ConfigDict, computed_field

from mendel_api.authoring.types import Purpose
from mendel_api.db import session_scope
from mendel_api.models import PipelineAuthoringSession
from mendel_api.refusals import REFUSES
from mendel_api.services import session

router = APIRouter(prefix="/pipeline/authoring", tags=["authoring"])

_FROZEN = ConfigDict(extra="forbid", frozen=True)


class AuthoringCallView(BaseModel):
    """One model call in the session, for the call panel (#182, #191)."""

    model_config = _FROZEN

    id: str
    purpose: str
    model: str
    input: int | None
    output: int | None
    cached: int | None
    duration_ms: int | None
    state: str
    response: str | None
    """Exactly what the model returned — a level-0 store (#182)."""
    cleared: Literal["deleted", "retention"] | None = None
    reply_format: str | None = None
    at: datetime

    @computed_field
    @property
    def purpose_words(self) -> str:
        """What the call was for, in words; a purpose no longer declared reads as its id."""
        try:
            return Purpose(self.purpose).words
        except ValueError:
            return self.purpose
"""One event of the conversation as the page reads it: the record's event and its `seq`."""


class MeasurerView(BaseModel):
    """One way a measurement can be measured, and where that runs (#134)."""

    model_config = _FROZEN

    measurement: str
    by: str
    runs: list[Literal["server", "pipeline"]]
    trusted: bool


class AuthoringVocabulary(BaseModel):
    """Every declared type and its states, and who can measure each measurement."""

    model_config = _FROZEN

    types: dict[str, list[str]]
    names: dict[str, str] = {}
    measurers: list[MeasurerView] = []
    measurements: dict[str, Measurement] = {}
    grains: dict[str, str] = {}
    """Each type's declared grain, `study` or `sample` (issue 494)."""


class FactHistoryEntry(BaseModel):
    model_config = _FROZEN
    seq: int
    value: HumanParamValue | list[HumanParamValue] | None = None
    origin: Literal["person_said", "measured", "model_read", "open", "varies"]
    selected: bool
    current: bool
    revision_id: str | None = None
    observation_id: str | None = None
    actor_kind: ActorKind = ActorKind.UNKNOWN
    who: str | None = None
    action: Literal["select", "retain", "retract", "inherit", "import", "observed"]
    at: datetime
    observed_at: datetime | None = None
    acknowledged_as: Literal["agreement", "retained", "selected", "obsolete"] | None = None
    acknowledged_at: datetime | None = None
    acknowledged_by: str | None = None
    acknowledged_kind: ActorKind | None = None
    legacy: bool = False


class FactHistoryView(BaseModel):
    model_config = _FROZEN
    subject: str
    entries: list[FactHistoryEntry]


@router.get(
    "/vocabulary",
    operation_id="authoringVocabulary",
    summary="The types a goal may name",
)
def vocabulary() -> AuthoringVocabulary:
    """Declared, public registry data. Registered before `/{session_id}`."""
    from mendel_api.services import measurers
    from mendel_api.services import registry as registry_service

    stack = registry_service.stack()
    types = registry_service.builder_types(stack)
    return AuthoringVocabulary(
        types={t: sorted(types[t]) for t in sorted(types)},
        names={t: n for t, n in sorted(stack.vocabulary.names.items()) if t in types},
        measurements=stack.measurements.measurements,
        measurers=[MeasurerView(**m.model_dump()) for m in measurers.index(stack)],
        grains={t: str(g) for t, g in sorted(stack.vocabulary.grains.items()) if t in types},
    )


@router.get(
    "/{session_id}/facts/{subject}/history", operation_id="authoringFactHistory", responses=REFUSES
)
def fact_history(session_id: str, subject: str) -> FactHistoryView:
    from mendel_api.services import decisions

    with session_scope() as db:
        row = db.get(PipelineAuthoringSession, session_id)
        if row is None:
            raise HTTPException(status_code=404, detail="authoring session not found")
        entries = decisions.history(row.draft_id, subject)
    return FactHistoryView(subject=subject, entries=entries)


@router.get(
    "/{session_id}/calls",
    operation_id="listAuthoringCalls",
    summary="The session's model calls, with what each returned",
    responses=REFUSES,
)
def list_calls(session_id: str) -> list[AuthoringCallView]:
    return [AuthoringCallView(**call) for call in session.calls(session_id)]
