"""The builder's HTTP surface (#463): the agent's chat, and what a person does directly beside it.

**The slow and the fast.** Starting a session, saying something and answering the agent's
question are accepted at once and answered by the AI worker; the reply arrives on the next poll,
written as the agent works. A person's own change, a corrected fact, a released tool, a canvas
edit and an uploaded sample answer in the response: they are the person's, recorded at once, and
the pipeline is built again so the canvas follows.

**The GET is the whole picture**: the thread, the canvas, what was understood, and what the AI
chose that nobody has reviewed. No provider text crosses this boundary; a failed turn carries a
declared code, written by the job.
"""

from datetime import datetime
from typing import Annotated, Literal

from comeni_ai.agent import events
from comeni_core.artifact.pipeline import AiProvenance
from comeni_core.declared.measurement import Measurement
from comeni_core.plan.draft import DraftGraph, DraftProvenance
from comeni_core.spell.marks import HumanParamValue
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from mendel_authoring.decisions import ActorKind, InputDecision
from mendel_authoring.payloads import DecisionChange
from mendel_resolver.goal import Goal
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from mendel_api import identity
from mendel_api.agent import chat, direct, loop, view
from mendel_api.agent import follow as agent_follow
from mendel_api.agent.console import ConsoleContext
from mendel_api.authoring.canvas import CanvasFrame
from mendel_api.authoring.types import Fact, Prose, TurnState
from mendel_api.db import session_scope
from mendel_api.models import PipelineAuthoringSession, PipelineDraft
from mendel_api.refusals import REFUSES
from mendel_api.services import agent_record as record
from mendel_api.services import changes, drafts, session
from mendel_api.settings import model_access

router = APIRouter(prefix="/pipeline/authoring", tags=["authoring"])

_FROZEN = ConfigDict(extra="forbid", frozen=True)


# ── what goes in ──────────────────────────────────────────────────────────────────────────


class BeginAuthoring(BaseModel):
    """What somebody wants, in their own words. **Prose, and nothing else**: a body that took a
    model id would let a browser choose what a provider is sent to."""

    model_config = _FROZEN

    prompt: Prose = Field(min_length=1)


class SayToAuthoring(BaseModel):
    """Words to the agent. **No revision**: saying something changes nothing by itself."""

    model_config = _FROZEN

    text: Prose = Field(min_length=1)
    console: ConsoleContext | None = None
    """What the person saw on Run → Console, carried by the page with their words (#511)."""
    mentions: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]{1,128}$")]] = Field(
        default=[], max_length=20)
    """What the person pointed at with @: a step's id, or `<step>.<setting>`. Ids only: never a
    path, a sample or a file."""


class AnswerQuestion(BaseModel):
    """The person's answer to the agent's question."""

    value: bool | int | float | str


class ReviewAiChoices(BaseModel):
    """The steps whose AI choices the person has looked at, or all of them."""

    nodes: list[str] | Literal["all"]


class EditAuthoringDraft(BaseModel):
    """The canvas as the person left it: the server reads what changed and records it."""

    model_config = _FROZEN

    graph: DraftGraph
    expected_revision: int = Field(ge=0)


class ChangeAuthoring(BaseModel):
    """The person's change to what is wanted, what they have, a fact, a tool or a setting."""

    model_config = _FROZEN

    change: DecisionChange
    expected_decision_revision: int | None = Field(default=None, ge=0)


class CorrectAuthoringFact(BaseModel):
    model_config = _FROZEN

    value: HumanParamValue | list[HumanParamValue] | None = None
    kind: Literal["measurement", "input"] = "measurement"
    expected_decision_revision: int | None = Field(default=None, ge=0)


class ReleaseToolChoice(BaseModel):
    model_config = _FROZEN

    type_id: str
    states: list[str] = Field(default_factory=list)
    expected_decision_revision: int | None = Field(default=None, ge=0)


# ── what comes out ────────────────────────────────────────────────────────────────────────


class AuthoringTurnView(BaseModel):
    model_config = _FROZEN

    seq: int
    role: Literal["person", "assistant"]
    state: TurnState
    text: str
    base_revision: int
    at: datetime


class AuthoringUsage(BaseModel):
    """What the session's model calls have cost so far — the header's count (#191)."""

    model_config = _FROZEN

    input: int = 0
    output: int = 0
    cached: int = 0
    calls: int = 0
    in_flight: bool = False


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


class AuthoringPosition(BaseModel):
    model_config = _FROZEN

    x: int
    y: int


class AiChoiceView(BaseModel):
    model_config = _FROZEN

    node: str
    what: str
    because: str = ""
    """The reason the AI gave for the choice."""


class _Seq(BaseModel):
    seq: int
    """The event's place in the conversation: a page resumes after the last one it has."""
    at: datetime | None = None
    """When it was recorded."""


class SaidEvent(events.Said, _Seq):
    pass


class TextEvent(events.Text, _Seq):
    pass


class ThoughtEvent(events.Thought, _Seq):
    pass


class ToolCallEvent(events.ToolCalled, _Seq):
    pass


class ToolResultEvent(events.ToolReturned, _Seq):
    pass


class CardEvent(events.Card, _Seq):
    pass


class CompactionEvent(events.Compacted, _Seq):
    pass


class UsageEvent(events.Used, _Seq):
    pass


class TurnEndEvent(events.Ended, _Seq):
    pass


AgentEventView = Annotated[
    SaidEvent | TextEvent | ThoughtEvent | ToolCallEvent | ToolResultEvent | CardEvent
    | CompactionEvent | UsageEvent | TurnEndEvent,
    Field(discriminator="kind"),
]
"""One event of the conversation as the page reads it: the record's event and its `seq`."""


class AuthoringSessionView(BaseModel):
    """Everything needed to restore the page, from one read."""

    model_config = _FROZEN

    id: str
    draft_id: str
    name: str
    goal: Goal | None
    facts: list[Fact] = []
    inputs: list[InputDecision] = []
    fact_subjects: list[str] = []
    decision_revision: int = 0
    projection_current: bool = True
    retired: bool = False
    usage: AuthoringUsage = AuthoringUsage()
    revision: int
    graph: DraftGraph
    """The draft as the server holds it — the canvas restores from this."""
    canvas: CanvasFrame | None = None
    steps_total: int = 0
    placement: dict[str, AuthoringPosition] = {}
    row_version: int
    model_configured: bool
    """Whether this installation has a model at all: the page says the builder needs one."""
    model: str | None = None
    """The model the builder talks to, as Settings names it; shown in the chat's input."""
    mode: Literal["review_after", "ask_first"] = "review_after"
    """Whether the agent asks before it changes the pipeline (*Ask first*)."""
    conversation_version: int = 0
    """Moves with every turn and event of the session's conversation."""
    turns: list[AuthoringTurnView]
    events: list[AgentEventView] = []
    """The conversation's record, in order (step 2 of the agent rework)."""
    revocable: list[str] = []
    """The revisions on the conversation's *changed the pipeline* cards that can still be taken
    back: nobody changed them again since."""
    working: bool = False
    """Whether the builder agent is answering now."""
    ai_unreviewed: list[AiChoiceView] = []
    """What the AI chose that nobody has reviewed yet, by step."""


class AuthoringStarted(BaseModel):
    model_config = _FROZEN

    session: AuthoringSessionView
    queued: bool
    """`False` when the queue already held this job: the turn will be answered once."""


class AuthoringSaid(BaseModel):
    model_config = _FROZEN

    seq: int
    queued: bool


class AuthoringReviewed(BaseModel):
    model_config = _FROZEN

    ai_unreviewed: list[AiChoiceView]


class AuthoringChanged(BaseModel):
    """The person's change, recorded, and the session as it now is."""

    model_config = _FROZEN

    moved: bool
    session: AuthoringSessionView


class AuthoringEdited(BaseModel):
    model_config = _FROZEN

    revision: int
    session: AuthoringSessionView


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


class AuthoringPreview(BaseModel):
    """The draft as `pipeline.yml` would read — **a preview, never the kept artifact.**"""

    model_config = _FROZEN

    revision: int
    state: Literal["ready", "empty", "illegal", "unavailable", "outdated"]
    text: str
    findings: list[str] = []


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


# ── operations ────────────────────────────────────────────────────────────────────────────


@router.post(
    "",
    operation_id="beginAuthoring",
    summary="Describe an analysis; the builder agent starts building it",
    status_code=status.HTTP_201_CREATED,
    responses=REFUSES,
)
async def begin(body: BeginAuthoring) -> AuthoringStarted:
    """An empty draft, a session, the person's words, and the agent's turn queued: the pending
    turn is in the response, so the page shows the agent working at once."""
    session_id, queued = await chat.start(body.prompt, identity.default_author())
    return AuthoringStarted(session=await run_in_threadpool(_view, session_id), queued=queued)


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
    "/{session_id}",
    operation_id="readAuthoring",
    summary="The whole session, as the page restores it",
    responses=REFUSES,
)
async def read(session_id: str) -> AuthoringSessionView:
    await chat.sweep(session_id)
    return await run_in_threadpool(_view, session_id)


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


@router.post(
    "/{session_id}/messages",
    operation_id="sayToAuthoring",
    summary="Say something to the builder agent",
    status_code=status.HTTP_202_ACCEPTED,
    responses=REFUSES,
)
async def say(session_id: str, body: SayToAuthoring) -> AuthoringSaid:
    seq, queued = await chat.say(session_id, body.text, body.console, body.mentions)
    return AuthoringSaid(seq=seq, queued=queued)


@router.post(
    "/{session_id}/questions/{question_id}",
    operation_id="answerAgentQuestion",
    summary="Answer a question the builder agent asked",
    status_code=status.HTTP_202_ACCEPTED,
    responses=REFUSES,
)
async def answer_question(session_id: str, question_id: str,
                          body: AnswerQuestion) -> AuthoringSaid:
    seq, queued = await chat.answer(session_id, question_id, body.value)
    return AuthoringSaid(seq=seq, queued=queued)


@router.get(
    "/{session_id}/events/stream",
    operation_id="followAgentEvents",
    summary="The conversation as it happens: recorded events after a cursor, then live ones",
    response_class=StreamingResponse,
)
async def follow_events(session_id: str, after: int = -1, follow: bool = True) -> StreamingResponse:
    conversation_id = await run_in_threadpool(loop.conversation_of, session_id)
    return StreamingResponse(agent_follow.following(conversation_id, after, follow=follow),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post(
    "/{session_id}/stop",
    operation_id="stopAgentTurn",
    summary="Stop the builder agent's turn at its next step",
    status_code=status.HTTP_202_ACCEPTED,
)
async def stop_turn(session_id: str) -> None:
    conversation_id = await run_in_threadpool(loop.conversation_of, session_id)
    await run_in_threadpool(record.request_stop, conversation_id)


class SetMode(BaseModel):
    model_config = _FROZEN

    mode: Literal["review_after", "ask_first"]


class Permission(BaseModel):
    """Allow or deny the changes a waiting turn holds."""

    model_config = _FROZEN

    allow: bool


@router.post(
    "/{session_id}/mode",
    operation_id="setAgentMode",
    summary="Whether the builder agent asks before it changes the pipeline",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=REFUSES,
)
async def set_mode(session_id: str, body: SetMode) -> None:
    await run_in_threadpool(chat.set_mode, session_id, body.mode)


@router.post(
    "/{session_id}/turns/{seq}/permission",
    operation_id="answerAgentPermission",
    summary="Allow or deny the changes a waiting turn holds (Ask first)",
    status_code=status.HTTP_202_ACCEPTED,
    responses=REFUSES,
)
async def permission(session_id: str, seq: int, body: Permission) -> AuthoringSaid:
    try:
        queued = await chat.permit(session_id, seq, body.allow)
    except KeyError:
        raise
    except LookupError as refused:
        raise HTTPException(status_code=409, detail=str(refused.args[0])) from None
    return AuthoringSaid(seq=seq, queued=queued)


class RevokeChanges(BaseModel):
    """Changes a turn made, to take back: their revisions, and the decision sequence the turn
    started from (both on its `files_changed` card)."""

    model_config = _FROZEN

    revisions: list[str] = Field(min_length=1, max_length=100)
    since: int = Field(ge=0)


class Revoked(BaseModel):
    model_config = _FROZEN

    moved: bool


@router.post(
    "/{session_id}/revoke",
    operation_id="revokeAgentChanges",
    summary="Take back changes a turn made, as they stood before it",
    responses=REFUSES,
)
def revoke(session_id: str, body: RevokeChanges) -> Revoked:
    who = identity.default_author()
    draft_id = direct._draft_of(session_id)
    try:
        moved = changes.restore(draft_id, body.revisions, body.since, who=who)
    except KeyError:
        raise
    except LookupError as refused:
        raise HTTPException(status_code=409, detail=str(refused.args[0])) from None
    if moved:
        direct._rebuild(session_id, draft_id, who)
    return Revoked(moved=moved)


@router.delete(
    "/{session_id}/turns/{seq}",
    operation_id="withdrawMessage",
    summary="Take back a message that is still waiting for its answer",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=REFUSES,
)
async def withdraw_message(session_id: str, seq: int) -> None:
    try:
        await run_in_threadpool(loop.withdraw, session_id, seq)
    except KeyError:
        raise
    except LookupError as refused:
        raise HTTPException(status_code=409, detail=str(refused.args[0])) from None


@router.post(
    "/{session_id}/turns/{seq}/retry",
    operation_id="retryAgentTurn",
    summary="Ask the builder agent again after its turn failed",
    status_code=status.HTTP_202_ACCEPTED,
    responses=REFUSES,
)
async def retry_turn(session_id: str, seq: int) -> AuthoringSaid:
    try:
        queued = await chat.retry(session_id, seq)
    except KeyError:
        raise
    except LookupError as refused:
        raise HTTPException(status_code=409, detail=str(refused.args[0])) from None
    return AuthoringSaid(seq=seq, queued=queued)


@router.post(
    "/{session_id}/reviewed",
    operation_id="reviewAiChoices",
    summary="Say you have looked at what the AI chose",
    responses=REFUSES,
)
async def reviewed(session_id: str, body: ReviewAiChoices) -> AuthoringReviewed:
    await run_in_threadpool(chat.review, session_id, body.nodes, identity.default_author())
    left = await run_in_threadpool(chat.unreviewed, session_id)
    return AuthoringReviewed(ai_unreviewed=[AiChoiceView(**m) for m in left])


@router.post(
    "/{session_id}/changes",
    operation_id="changeAuthoring",
    summary="Change what you want or what is known about your data",
    responses=REFUSES,
)
def change_authoring(session_id: str, body: ChangeAuthoring) -> AuthoringChanged:
    moved = direct.apply(session_id, body.change, who=identity.default_author(),
                         expected_revision=body.expected_decision_revision)
    return AuthoringChanged(moved=moved, session=_view(session_id))


@router.post(
    "/{session_id}/facts/{subject}",
    operation_id="correctAuthoringFact",
    summary="Correct a fact or an input",
    responses=REFUSES,
)
def correct_fact(session_id: str, subject: str, body: CorrectAuthoringFact) -> AuthoringChanged:
    change = DecisionChange(kind=body.kind, subject=subject, value=body.value)
    moved = direct.apply(session_id, change, who=identity.default_author(),
                         expected_revision=body.expected_decision_revision)
    return AuthoringChanged(moved=moved, session=_view(session_id))


@router.post(
    "/{session_id}/release-tool",
    operation_id="releaseAuthoringTool",
    summary="Let the engine choose a producer again",
    responses=REFUSES,
)
def release_tool(session_id: str, body: ReleaseToolChoice) -> AuthoringChanged:
    change = DecisionChange(kind="pin", subject=body.type_id, states=body.states, retract=True)
    moved = direct.apply(session_id, change, who=identity.default_author(),
                         expected_revision=body.expected_decision_revision)
    return AuthoringChanged(moved=moved, session=_view(session_id))


@router.post(
    "/{session_id}/edits",
    operation_id="editAuthoringDraft",
    summary="Record a direct edit on the canvas",
    responses=REFUSES,
)
def edit(session_id: str, body: EditAuthoringDraft) -> AuthoringEdited:
    """A canvas edit (#395): what it means — a step removed, a tool swapped, a value typed — is
    the person's change at once. A move is layout and writes nothing."""
    revision = direct.edit(session_id, body.graph, who=identity.default_author(),
                           expected_revision=body.expected_revision)
    return AuthoringEdited(revision=revision, session=_view(session_id))


@router.post(
    "/{session_id}/tidy",
    operation_id="tidyAuthoringCanvas",
    summary="Lay the canvas out again",
    responses=REFUSES,
)
def tidy(session_id: str) -> AuthoringSessionView:
    """**Tidy**: the drawing laid out afresh with the current geometry, and kept. Layout only."""
    view.tidy(session_id)
    return _view(session_id)


@router.get(
    "/{session_id}/preview",
    operation_id="previewAuthoring",
    summary="The pipeline as it would read now",
    responses=REFUSES,
)
def preview(session_id: str) -> AuthoringPreview:
    with session_scope() as db:
        row = db.get(PipelineAuthoringSession, session_id)
        if row is None:
            raise KeyError(session_id)
        draft_id = row.draft_id
        stored = db.get(PipelineDraft, draft_id)
        provenance = DraftProvenance.model_validate(stored.provenance or {})
    shown = drafts.preview(draft_id, ai=_ai_for(provenance))
    return AuthoringPreview(
        revision=shown.revision, state=shown.state, text=shown.text, findings=shown.findings
    )


# ── helpers ───────────────────────────────────────────────────────────────────────────────


def _ai_for(provenance: DraftProvenance) -> AiProvenance:
    return session.ai_for(provenance)


def _view(session_id: str) -> AuthoringSessionView:
    picture = view.read(session_id)
    talking = model_access("builder", "agent")
    return AuthoringSessionView(
        **{k: v for k, v in picture.items() if k not in ("turns", "usage", "graph", "goal")},
        goal=Goal.model_validate(picture["goal"]) if picture["goal"] else None,
        usage=AuthoringUsage(**picture["usage"]),
        graph=DraftGraph.model_validate(picture["graph"] or {}),
        model_configured=talking is not None,
        model=getattr(talking, "model", None) or None,
        turns=[AuthoringTurnView(**t) for t in picture["turns"]],
        ai_unreviewed=[AiChoiceView(**m) for m in chat.unreviewed(session_id)],
    )
