"""What the API remembers.

**One table in slice 1, and the restraint is the point.** The registry is files by decision
(issue #43), and `pipeline.yml` is the artifact rather than a projection of rows. What is
genuinely not recoverable from disk is *when a check last ran*, so that is what is stored.

`test_the_registry_is_not_in_the_database` holds it: a second table is a deliberate act
rather than a drift.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from comeni_ai.agent.events import EventKind
from comeni_core.artifact.gates import Gate
from mendel_forge.proposals.proposal import EventKind as ProposalEventKind
from mendel_forge.proposals.proposal import State as ProposalState
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    event,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from mendel_api.authoring.types import (
    AgentMode,
    AgentName,
    Purpose,
    TurnRole,
    TurnState,
)
from mendel_api.db import Base
from mendel_api.invocations import Agent, InvocationPurpose, InvocationState
from mendel_api.shapes import Json


def _one_of(enum: type[StrEnum], length: int, name: str) -> Enum:
    """A `VARCHAR(length)` that holds only `enum`'s values, with a CHECK named
    `ck_<table>_<name>` (issue 274).

    Built from the enum, so a new member changes this and the drift tests ask for the
    migration: `alembic check` by name, `test_each_check_names_exactly_its_enum` by value. Not
    a native Postgres enum, for the reason `GateRun.state` gives. `validate_strings` refuses an
    unknown value in Python, before the database does; `length` keeps the column's width.
    """
    return Enum(enum, native_enum=False, create_constraint=True, validate_strings=True,
                length=length, name=name, values_callable=lambda e: [m.value for m in e])


def _quoted(enum: type[StrEnum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum)


class GateState(StrEnum):
    """Where a gate's row is. Queued and running are live (`services.gates.LIVE`); passed and
    failed end it. Here rather than in `services.gates`, which imports this module."""

    QUEUED = "queued"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"


class ReplyCleared(StrEnum):
    """Why a model's reply text is gone though the model answered (Part H)."""

    DELETED = "deleted"
    """Its draft was deleted; the call's record outlives it."""
    RETENTION = "retention"
    """The installation's limit for model replies passed."""


class RetirementReason(StrEnum):
    AMBIGUOUS = "ambiguous"
    OBSOLETE_PROTOCOL = "obsolete_protocol"


class RetentionSweep(Base):
    """One category's share of one pass of the daily sweep (Part H): what retention removed, so a
    laboratory can see that deletion happened. A pass with nothing to do still writes its zeros:
    *nothing was due* is an answer, and silence would read as a sweep that never ran."""

    __tablename__ = "retention_sweep"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ran_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    category: Mapped[str] = mapped_column(String(32))
    removed: Mapped[int] = mapped_column(Integer)


class InstallationSetting(Base):
    """One setting chosen in the menu, for the whole installation (spec §8).

    **One row per setting rather than one document**, so two people saving two different
    settings cannot overwrite each other, and each row says who changed it last. `updated_by` is
    attribution, not authentication. No history table: nothing needs one yet.

    A secret's `value` is sealed text (`services/settings_codec.py`), never the secret.
    """

    __tablename__ = "installation_setting"

    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[Any] = mapped_column(Json)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[str] = mapped_column(String(200))


class PipelineDraft(Base):
    """A graph somebody is still drawing.

    **The third table, and the first one's docstring said that would be a deliberate act.**
    This is that act. Issue #43 decided *declared* data is files — contracts, rules,
    vocabularies — because those need diff, blame, review, signature and merge, which are the
    five things a cited registry sells. **A draft needs none of them until it is landed**, and
    `POST /drafts/{id}/keep` is landing: it validates, refuses anything illegal, and writes the
    `pipeline.yml` that is the actual artifact.

    `id` is `secrets.token_hex(16)` rather than a serial. `routes/build.py` states why the API
    cannot take a path — invariant 15, no input accepts a sample identifier, a filename or a
    path — and an opaque id is the alternative that does not become one. A serial would be
    guessable, which is the next-worst thing.

    `graph` is a JSON column holding a `DraftGraph`. Stored **whole** rather than shredded into
    node and edge tables: the client owns the working graph and sends it whole, and a schema
    that could hold half a graph would be a second definition of what a graph is.

    `who` is ATTRIBUTION, not authentication.
    """

    __tablename__ = "pipeline_draft"

    decision_revision: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    confirmed_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """The decision revision the goal was confirmed at (*That's right*), or `None` while it
    never was. Recorded rather than inferred from *a want is present* (Part I.0 §6.2): the rows
    hold the want from the first sentence on."""
    decision_sequence: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    projection_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    projection_current: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true")
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    who: Mapped[str] = mapped_column(String(200), index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    graph: Mapped[dict] = mapped_column(Json)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    provenance: Mapped[dict] = mapped_column(Json, default=dict)
    """Who settled what, per decision rather than per session (§1.8).

    A sidecar rather than fields on the graph's nodes: the browser owns the graph and sends it
    whole, so anything written into it is something the next PUT can overwrite. Provenance is
    the server's record of a mixed session — this node from the resolver, that one a person
    chose, this setting a model answered — and it must survive a client that knows nothing
    about it. Task 4 is what fills it.

    **Empty is a truthful default.** A draft nobody authored conversationally has no mixed
    provenance to record, and `{}` says exactly that."""
    revision: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    """Monotonic, and the thing every mutating authoring request is checked against.

    **Not `updated_at`.** Two writes inside one clock tick are indistinguishable by timestamp,
    and the comparison a stale proposal needs is equality against a number the client was shown
    — `AcceptProposal.expected_revision`. It is named `revision` because the browser displays it
    and *revision 4* is what a person is looking at.

    A draft that existed before this column is revision 0, which is correct rather than a
    placeholder: it has had no authoring turn, so nothing has been proposed against it."""
    kept_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """When `keep` last wrote this draft's `pipeline.yml`; null if it never has. **The one record
    of keeping** (issue 277): the file is the artifact, and its existence alone says nothing."""
    kept_graph: Mapped[str | None] = mapped_column(String(71), nullable=True)
    """The fingerprint of the graph that was kept (`drafts.fingerprint`), so the listing can say
    *changed since kept* by content — whichever path edited the graph, and not for a rename."""
    kept_digest: Mapped[str | None] = mapped_column(String(71), nullable=True)
    """`Pipeline.content_digest()` of the artifact written: the join key to a run."""


class GateRun(Base):
    """A gate somebody asked for, and what came back.

    **The fourth table.** The first one's docstring said a second would be a deliberate act,
    and every one since has had to argue for itself. This one holds what the artifact cannot:
    `Pipeline.gate` records the strongest gate a pipeline *passed*, and says nothing about who
    asked, when, or what Nextflow printed on the way to failing. A person watching a 900s stub
    run needs all three, and none of them is recoverable from disk.

    **`output` is a tool's own text** — the same kind of field `GateFailure.tool_message`
    already is on the egress surface, with a real author who is not us. It is stored and shown
    to the person who asked for the gate. It must never be folded into an egress payload
    without going through `tests/guards/test_egress.py` first: `guarded` sets `tool_message` to
    `None` for a reason, and a tool's stderr is exactly where a path would appear.

    **This is not run history.** `docs/design/execution-boundary.md` §2 — a gate is Mendel's
    artifact checking itself on data somebody else published; a *run* takes a laboratory's
    samplesheet, belongs to Wiener, and has no row here. The day one of these carries an input
    path, the boundary has moved without anybody deciding to move it.
    """

    __tablename__ = "gate_run"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    draft_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("pipeline_draft.id", ondelete="RESTRICT"), index=True
    )
    """The draft this gate ran. A key (issue 274): nothing deletes a draft, and a gate cannot
    outlive one by being written against an id that names nothing."""
    who: Mapped[str] = mapped_column(String(200))
    """ATTRIBUTION, not authentication, exactly as on `PipelineDraft`."""
    gate: Mapped[str] = mapped_column(_one_of(Gate, 16, "gate"))
    state: Mapped[str] = mapped_column(_one_of(GateState, 16, "state"), index=True)
    """`queued` | `running` | `passed` | `failed`.

    A plain column rather than a native enum: adding a state to a Postgres enum is a migration,
    and `Gate` in `comeni_core.artifact.gates` is already the closed vocabulary that matters
    here. The service converts on the way out, so nothing downstream sees the string.
    """
    output: Mapped[str] = mapped_column(Text, default="")
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index(
            "ix_gate_run_one_live",
            "draft_id",
            unique=True,
            postgresql_where=text("state IN ('queued', 'running')"),
        ),
    )
    """At most one *live* gate per draft (issue 278): two would write over each other's
    `main.nf` and stamp `pipeline.yml` in turn. The SQL spells out `services.gates.LIVE`, held to
    it by `test_the_live_gate_index_names_the_live_states`; `gates.request` refuses first, and
    this is the half that cannot be raced."""


class AiInvocation(Base):
    """One call to a model, and everything needed to judge it afterwards.

    The model transport is shared, so one audit table serves every agent; `agent` says whose
    call it was.

    Every field a response must record is a column here rather than a JSON blob, because these
    are exactly the fields a prompt evaluation aggregates over: which model, which prompt
    version, how long, how many tokens, and did it work.

    **No table holds a provider key**, and this is the one where one would go.
    `provider` and `model` name the lane; the credential lives in the environment and reaches
    `comeni_ai.access` and nothing else. `test_the_model_call_audit_holds_no_credential` is what
    says so in a way that fails.

    `prompt_digest` is over the *rendered* prompt, so two calls differing only in dossier
    content are distinguishable. `input_digests` carries the source and registry digests the
    call was made against, which is what makes an answer reproducible at all.
    """

    __tablename__ = "ai_invocation"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    agent: Mapped[str] = mapped_column(_one_of(Agent, 32, "agent"), index=True)
    """Whose call: the builder's or the forge's."""
    purpose: Mapped[str] = mapped_column(String(24), index=True)
    """An `InvocationPurpose` for the forge, a `Purpose` for the builder — one member per
    committed prompt id. Held to its agent's set by `ck_ai_invocation_agent_purpose`."""
    model: Mapped[str] = mapped_column(String(200))
    provider: Mapped[str] = mapped_column(String(64), default="")
    prompt_id: Mapped[str] = mapped_column(String(120), index=True)
    prompt_version: Mapped[str] = mapped_column(String(16), default="")
    prompt_digest: Mapped[str] = mapped_column(String(64))
    """Over the rendered prompt, not the template."""
    input_digests: Mapped[dict] = mapped_column(Json, default=dict)
    """Source and registry digests. What makes the answer reproducible."""
    temperature: Mapped[float | None] = mapped_column(Float, nullable=True)
    state: Mapped[str] = mapped_column(_one_of(InvocationState, 16, "state"), index=True)
    """An `InvocationState` value. `refused` — the answer did not validate — is separate from
    `failed` — the provider did not answer. Folding them hides the finding worth measuring."""
    failure_code: Mapped[str] = mapped_column(String(16), default="")
    """A declared diagnostic code, never a provider's own message."""
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """Input tokens the provider served from its prompt cache (#183). Null when it said nothing."""
    response: Mapped[str | None] = mapped_column(Text, nullable=True)
    """Exactly what the model returned, admitted or refused (#182). A level-0 store: a reply can
    echo the person's words."""
    response_cleared: Mapped[str | None] = mapped_column(
        _one_of(ReplyCleared, 16, "response_cleared"), nullable=True
    )
    """Why `response` is empty though the model answered: its draft was deleted, or the
    installation's retention limit passed (Part H). Null while the text is kept."""
    response_cleared_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    conversation_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    """The conversation a call belongs to (#191). No foreign key: a deleted conversation must not
    take its audit rows with it."""
    reply_format: Mapped[str | None] = mapped_column(String(32), nullable=True)
    """How the reply's shape was asked for (#194): `in_prompt`, or the provider format the server
    enforced (`ollama`, …). Null on rows written before it was recorded."""
    """Nullable because a provider supplies them or does not, and a local Ollama lane often
    does not. A zero would be a measurement; a null is the absence of one."""

    __table_args__ = (
        # A purpose is scoped by its agent (`Purpose`'s docstring): both declare a `chat`, so
        # the pair is what is closed, not either column alone (issue 274).
        CheckConstraint(
            f"(agent = 'forge' AND purpose IN ({_quoted(InvocationPurpose)})) OR "
            f"(agent = 'builder' AND purpose IN ({_quoted(Purpose)}))",
            name="agent_purpose",
        ),
    )


@event.listens_for(AiInvocation, "before_insert")
def _no_text_for_a_deleted_session(mapper, connection, target) -> None:
    """**A reply that lands after its draft was deleted keeps no text** (Part H, review finding
    2). A model call can be in flight while a person deletes the draft; its row is written when
    the model answers, after the deletion cleared the rows that existed. `FOR SHARE` makes the
    two meet in one order: a deletion in progress is waited for, and one that waits on this
    insert clears it afterwards (`deletion.delete_draft` clears replies after the sessions go).
    """
    if target.conversation_id is None or target.response is None:
        return
    alive = connection.execute(
        text("SELECT 1 FROM agent_conversation WHERE id = :s FOR SHARE"),
        {"s": target.conversation_id},
    ).first()
    if alive is None:
        target.response = None
        target.response_cleared = ReplyCleared.DELETED.value
        target.response_cleared_at = datetime.now(UTC)


class AgentConversation(Base):
    """One conversation with an agent (forge plan, slice 0): it owns its turns (`AgentTurn`) and
    events (`AgentEvent`), and its mode. What it is about is the subject's own row, which points
    here: a build session today, a forge proposal later.

    `row_version` moves with every event and turn change, so a page polling it notices new ones.
    """

    __tablename__ = "agent_conversation"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    agent: Mapped[str] = mapped_column(_one_of(AgentName, 16, "agent"), index=True)
    mode: Mapped[str] = mapped_column(_one_of(AgentMode, 16, "mode"),
                                      default=AgentMode.REVIEW_AFTER.value,
                                      server_default=AgentMode.REVIEW_AFTER.value)
    """`AgentMode`: whether the agent asks before it changes anything (step 2, slice 5)."""
    row_version: Mapped[int] = mapped_column(Integer, default=1)
    event_seq: Mapped[int] = mapped_column(Integer, default=-1, server_default="-1")
    """The last event `seq` given out. Never goes back, so a deleted turn's numbers are never
    reused for events a page or a follower has already passed."""
    turn_seq: Mapped[int] = mapped_column(Integer, default=-1, server_default="-1")
    """The last turn `seq` given out, likewise: a withdrawn message's numbers, and so its job id,
    are never taken by the next one."""
    who: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PipelineAuthoringSession(Base):
    """One conversation about one draft.

    **The twelfth table, and the argument is the one every table here has had to make: does
    deleting it change a build?** It does not. Delete every row in this table and the three
    below it and `pipeline_draft` still opens, still validates and still keeps — what is lost is
    the *account* of how the graph came to look that way, which is exactly the split issue #43
    drew. Declared data is files; a half-finished conversation is workflow state.

    Deleting the draft is the other direction and is not symmetric: the working copy goes, and
    these rows are what `ondelete="RESTRICT"` refuses to orphan. A session about a draft that no
    longer exists is a transcript nobody can act on, so the delete is refused rather than
    cascaded — `test_no_foreign_key_cascades` is what keeps that true for the whole schema.

    **What is deliberately not here**: contracts, types, roles or vocabulary (issue #43, and
    `test_the_registry_is_not_in_the_database`); a credential of any kind (the provider key
    lives in the environment and reaches `comeni_ai.access` and nothing else); a provider's own
    error text (`failure_code` on `ai_invocation` carries a declared code instead); and any
    runtime sample data, which is invariant 15: an analysis's samples are `AnalysisData`'s.

    `blueprint` is what the **resolver** produced when the pipeline was last built, stored
    whole, so the canvas draws one resolution rather than a fresh one per read.

    `row_version` is optimistic concurrency on the session itself: two tabs on one conversation
    is the ordinary case.
    """

    __tablename__ = "pipeline_authoring_session"

    retired: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    retirement_reason: Mapped[str | None] = mapped_column(
        _one_of(RetirementReason, 32, "retirement_reason"), nullable=True
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    draft_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("pipeline_draft.id", ondelete="RESTRICT"), unique=True, index=True
    )
    """**Unique**, because the MVP does not support several sessions on one draft.

    One conversation per draft: a second conversation is a second draft."""
    blueprint: Mapped[dict] = mapped_column(Json, default=dict)
    registry_digest: Mapped[str] = mapped_column(String(80), default="")
    """Which layer stack the blueprint was resolved against. A blueprint outlives the registry
    that produced it, and `MF0301`'s lesson one product over: a green answer about a layer that
    has since moved is a statement about something that no longer exists.

    **80, not 64.** It was 64 for a commit, which is a hex digest's length — and a `Digest` is
    `sha256:` plus 64 hex, seventy-one characters. Postgres would have refused the first
    blueprint ever stored, and nothing wrote one until Task 6."""
    row_version: Mapped[int] = mapped_column(Integer, default=1)
    who: Mapped[str] = mapped_column(String(200), index=True)
    """ATTRIBUTION, not authentication, exactly as on `PipelineDraft` and `GateRun`."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    conversation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("agent_conversation.id", ondelete="RESTRICT"), unique=True,
        index=True)
    """The conversation about this draft (`AgentConversation`): one per session."""


class AgentTurn(Base):
    """One turn of an authoring conversation, in a fixed order.

    **The thirteenth table.** `seq` is what makes the order explicit rather than emergent: two
    turns written inside one clock tick sort arbitrarily by `at`, and a transcript that reorders
    itself on reload is the defect a timestamp ordering hides until the machine is fast enough.
    Unique per session, so the ordering cannot be ambiguous even in principle.

    **A user turn appears immediately and its answer is a separate row**, which is why `state`
    exists. The assistant's turn is written `pending` the moment the person's is accepted, so
    the transcript can draw the waiting instead of the browser inventing a placeholder that
    reload would lose. `failed` is not `answered` with empty content — folding them hides the
    only thing worth measuring about a provider.

    `base_revision` is the draft revision this turn was composed against, so a reply that
    arrives after the draft moved can be recognised as stale rather than applied.
    """

    __tablename__ = "agent_turn"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("agent_conversation.id", ondelete="RESTRICT"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)
    """Explicit order within the conversation. See the class docstring: `at` is not an ordering."""
    role: Mapped[str] = mapped_column(_one_of(TurnRole, 16, "role"))
    """`person` or `assistant`. The same distinction `AuthoringRole` draws at the door."""
    state: Mapped[str] = mapped_column(_one_of(TurnState, 16, "state"), index=True)
    """A `TurnState` value — `pending`, `answered` or `failed`."""
    text: Mapped[str] = mapped_column(Text, default="")
    """The person's own words. Free text with a real author — which door carries it and what
    may be in it is
    `tests/guards/test_egress.py`'s to declare, not this docstring's to assume."""
    base_revision: Mapped[int] = mapped_column(Integer, default=0)
    base_decision_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    """The decisions as they stood when the person spoke (Part I.0, review I3): a model's heard
    change is recorded only if nothing moved since — a click made while the worker was busy wins.
    `None` on turns written before it existed."""
    ai_invocation_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("ai_invocation.id", ondelete="RESTRICT"), nullable=True
    )
    """The audit row for the call that produced this turn."""
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    __table_args__ = (
        Index("ix_agent_turn_order", "conversation_id", "seq", unique=True),
    )


class AgentEvent(Base):
    """One event of an agent conversation, in a fixed order (step 2 of the agent rework).

    **The record a conversation is.** The model's history is built from these rows
    (`comeni_ai.agent.history`), the chat draws them, and a replay reads them back; the turn rows
    above are only envelopes (state, revisions, the call that answered). Text a model is still
    writing is not here: it streams over Redis and lands as one `text` event when complete.

    `seq` is unique per conversation, so the order is explicit, as `AgentTurn.seq` is.
    `body` is the event as `comeni_ai.agent.events` declares it, without its `kind` and `turn`,
    which are columns.
    """

    __tablename__ = "agent_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("agent_conversation.id", ondelete="RESTRICT"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)
    turn_seq: Mapped[int] = mapped_column(Integer)
    """The turn the event belongs to: `AgentTurn.seq`."""
    kind: Mapped[str] = mapped_column(_one_of(EventKind, 16, "kind"))
    body: Mapped[dict] = mapped_column(Json, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_agent_event_order", "conversation_id", "seq", unique=True),
    )


# Register draft-owned decisions in the same metadata Alembic and existing consumers read.
from mendel_api.decision_models import (  # noqa: E402, F401
    PipelineAsked,
    PipelineAskedRevision,
    PipelineEvidenceAccess,
    PipelineExclusion,
    PipelineExclusionRevision,
    PipelineFact,
    PipelineFactRevision,
    PipelineInput,
    PipelineInputRevision,
    PipelineObservation,
    PipelineOptionalInput,
    PipelineOptionalInputRevision,
    PipelineParameter,
    PipelineParameterRevision,
    PipelineProducer,
    PipelineProducerRevision,
    PipelineReview,
    PipelineReviewRevision,
    PipelineRole,
    PipelineRoleRevision,
    PipelineSource,
    PipelineSourceRevision,
    PipelineWant,
    PipelineWantRevision,
    PipelineWhole,
    PipelineWholeRevision,
)


class DecisionMigrationDisposition(StrEnum):
    ALREADY_ROWS = "already_rows"
    MANUAL = "manual"
    CONFIRMED = "confirmed"
    MANUAL_CONFIRMED = "manual_confirmed"
    GATHERING = "gathering"
    UNDERSTANDING = "understanding"
    AMBIGUOUS_MANUAL = "ambiguous_manual"
    OBSOLETE_PROTOCOL = "obsolete_protocol"


class PipelineDecisionMigration(Base):
    """Frozen legacy provenance; an archive, never a current decision fallback."""

    __tablename__ = "pipeline_decision_migration"
    draft_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("pipeline_draft.id", ondelete="RESTRICT"), primary_key=True
    )
    version: Mapped[str] = mapped_column(String(16))
    disposition: Mapped[str] = mapped_column(
        _one_of(DecisionMigrationDisposition, 24, "disposition")
    )
    reason: Mapped[str | None] = mapped_column(String(24), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot: Mapped[dict] = mapped_column(Json)


class SyncOutcome(StrEnum):
    RUNNING = "running"
    OK = "ok"
    FAILED = "failed"


class CatalogueSync(Base):
    """One sync of an upstream catalogue (forge part 1). A failed one is kept: the page says the
    catalogue is stale and why, and the modules stay as the last good sync left them."""

    __tablename__ = "catalogue_sync"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    test_data_commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome: Mapped[str] = mapped_column(_one_of(SyncOutcome, 16, "outcome"))
    modules: Mapped[int | None] = mapped_column(Integer, nullable=True)
    problems: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class CatalogueModule(Base):
    """One upstream module as the last good sync read it.

    **No state column**: a module's state against the registry is computed on read
    (`mendel_forge.state`), because the registry changes without a sync. The columns are what is
    filtered or sorted; `document` is everything else the source declared. A module gone upstream
    is marked `gone`, never deleted.
    """

    __tablename__ = "catalogue_module"

    source: Mapped[str] = mapped_column(String(32), primary_key=True)
    path: Mapped[str] = mapped_column(String(255), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    tool_version: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    topics: Mapped[list[str]] = mapped_column(ARRAY(String(64)))
    formats_in: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    formats_out: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    mentions_in: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    """Formats only a description names: looked at on request, never counted as declared."""
    mentions_out: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list)
    upstream_changed: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    search: Mapped[str] = mapped_column(Text)
    document: Mapped[dict] = mapped_column(Json)
    seen_in: Mapped[int] = mapped_column(
        Integer, ForeignKey("catalogue_sync.id", ondelete="RESTRICT"), index=True
    )
    gone: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    __table_args__ = (
        Index("ix_catalogue_module_topics", "topics", postgresql_using="gin"),
        Index("ix_catalogue_module_formats_in", "formats_in", postgresql_using="gin"),
        Index("ix_catalogue_module_formats_out", "formats_out", postgresql_using="gin"),
        Index("ix_catalogue_module_search", "search", postgresql_using="gin",
              postgresql_ops={"search": "gin_trgm_ops"}),
    )


class ForgeAdaptation(Base):
    """One module at one tool version being forged into registry files (forge MVP 3, #364).

    **Kept when abandoned** (`abandoned_at`): its revisions are the record of who proposed and
    who decided what, and a later adaptation may depend on it."""

    __tablename__ = "forge_adaptation"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    path: Mapped[str] = mapped_column(String(255), index=True)
    version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    base: Mapped[str] = mapped_column(String(128))
    """The registry it was started over (`git describe`, else the layer digest)."""
    reforge: Mapped[str | None] = mapped_column(String(255), nullable=True)
    """The contract id it re-forges, when it started from an imported tool."""
    phase: Mapped[str] = mapped_column(String(16))
    depends_on: Mapped[list] = mapped_column(Json, default=list)
    started_by: Mapped[str] = mapped_column(String(128))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    abandoned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ForgeItem(Base):
    """Where an item stands; its history is `forge_revision`."""

    __tablename__ = "forge_item"

    adaptation: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_adaptation.id", ondelete="RESTRICT"), primary_key=True
    )
    item: Mapped[str] = mapped_column(String(255), primary_key=True)
    piece: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    current_n: Mapped[int] = mapped_column(Integer)


class ForgeRevision(Base):
    """One move on one item, append-only. `(adaptation, item, n)` is unique, so two decisions
    against the same revision cannot both land."""

    __tablename__ = "forge_revision"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    adaptation: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_adaptation.id", ondelete="RESTRICT"), index=True
    )
    item: Mapped[str] = mapped_column(String(255))
    n: Mapped[int] = mapped_column(Integer)
    piece: Mapped[str] = mapped_column(String(16))
    move: Mapped[str] = mapped_column(String(24))
    actor: Mapped[str] = mapped_column(String(16))
    value: Mapped[Any] = mapped_column(Json, nullable=True)
    because: Mapped[str | None] = mapped_column(Text, nullable=True)
    invocation: Mapped[str | None] = mapped_column(String(32), nullable=True)
    by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_forge_revision_once", "adaptation", "item", "n", unique=True),)


class ForgeReview(Base):
    """Advice about one immutable revision; never an item command."""

    __tablename__ = "forge_review"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    adaptation: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_adaptation.id", ondelete="RESTRICT"), index=True)
    item: Mapped[str] = mapped_column(String(255))
    revision: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text)
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    file: Mapped[str | None] = mapped_column(String(255), nullable=True)
    model: Mapped[str] = mapped_column(String(255))
    invocation: Mapped[str] = mapped_column(String(32))
    __table_args__ = (Index("ix_forge_review_once", "adaptation", "item", "revision", unique=True),)


class ForgeTestRun(Base):
    """One test of one attempt, run in Wiener. `digest` is the draft it ran against: green counts
    for that draft alone. `run_id` is empty when the run never started; `says` is why."""

    __tablename__ = "forge_test_run"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    adaptation: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_adaptation.id", ondelete="RESTRICT"), index=True
    )
    attempt: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(128))
    digest: Mapped[str] = mapped_column(String(64))
    run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state: Mapped[str] = mapped_column(String(16), index=True)
    says: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    heard_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    """When Wiener last answered about this run."""
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_forge_test_run_once", "adaptation", "attempt", "name",
                            unique=True),)


class ForgePullRequest(Base):
    """One forge pull request on the registry. **At most one is open**, enforced here, so the next
    starts after it merges and nothing needs rebasing. `digest` is the draft it carries."""

    __tablename__ = "forge_pull_request"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    adaptation: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_adaptation.id", ondelete="RESTRICT"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    url: Mapped[str] = mapped_column(String(255))
    branch: Mapped[str] = mapped_column(String(255))
    state: Mapped[str] = mapped_column(String(16))
    checks: Mapped[str] = mapped_column(String(16))
    head: Mapped[str] = mapped_column(String(64))
    says: Mapped[str | None] = mapped_column(Text, nullable=True)
    digest: Mapped[str] = mapped_column(String(64))
    opened_by: Mapped[str] = mapped_column(String(128))
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    merged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_forge_pull_request_one_open", "state", unique=True,
                            postgresql_where=text("state = 'open'")),)


class ForgeRelease(Base):
    """A registry release a person cut here. **One is being cut at a time**, enforced here."""

    __tablename__ = "forge_release"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[str] = mapped_column(String(32), unique=True)
    notes: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(String(16))
    says: Mapped[str | None] = mapped_column(Text, nullable=True)
    commit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cut_by: Mapped[str] = mapped_column(String(128))
    cut_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_forge_release_one_cutting", "state", unique=True,
                            postgresql_where=text("state = 'cutting'")),)


class ForgeStep(Base):
    """What the AI did, in order: each step, attempt, refusal and call total. The chat follows
    these as they happen and reads them back later, so progress and history are one record."""

    __tablename__ = "forge_step"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    adaptation: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_adaptation.id", ondelete="RESTRICT"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(16))
    data: Mapped[dict] = mapped_column(Json, default=dict)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_forge_step_once", "adaptation", "seq", unique=True),)


class ForgeMessage(Base):
    """The chat beside an adaptation: the person's messages, the AI's replies and the engine's
    notes (an invalid reply, an assembly result). `commands` are the AI's proposals it carried."""

    __tablename__ = "forge_message"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    adaptation: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_adaptation.id", ondelete="RESTRICT"), index=True
    )
    seq: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(16))
    item: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content: Mapped[str] = mapped_column(Text)
    invocation: Mapped[str | None] = mapped_column(String(32), nullable=True)
    commands: Mapped[list] = mapped_column(Json, default=list)
    details: Mapped[list] = mapped_column(Json, default=list)
    """Why, in the engine's words, for a person who asks: the message itself stays a sentence."""
    pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    """A person's message whose reply is still being written."""
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_forge_message_once", "adaptation", "seq", unique=True),)


class ForgeProposal(Base):
    """One change to the registry, grouped by tool (forge plan, slice 2a): the root of a
    `mendel_forge.proposals.Proposal`. Its modules, items, revisions and life are the four tables
    after it; nothing here is overwritten but the proposal's own state.

    **Kept when closed**: its revisions are the record of who proposed and who decided what."""

    __tablename__ = "forge_proposal"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    tool: Mapped[str] = mapped_column(String(255), index=True)
    reason: Mapped[dict] = mapped_column(Json)
    """`Import`, `Recreate` or `Update`, as the domain dumps it."""
    state: Mapped[str] = mapped_column(_one_of(ProposalState, 16, "state"), index=True)
    assembly: Mapped[str | None] = mapped_column(String(80), nullable=True)
    tests: Mapped[dict | None] = mapped_column(Json, nullable=True)
    failure: Mapped[str | None] = mapped_column(Text, nullable=True)
    pull_request: Mapped[int | None] = mapped_column(Integer, nullable=True)
    depends_on: Mapped[list] = mapped_column(Json, default=list)
    opened_by: Mapped[str] = mapped_column(String(128))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    row_version: Mapped[int] = mapped_column(Integer, default=1)


class ForgeProposalModule(Base):
    __tablename__ = "forge_proposal_module"

    proposal: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_proposal.id", ondelete="RESTRICT"), primary_key=True)
    module: Mapped[str] = mapped_column(String(255), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)


class ForgeProposalItem(Base):
    """Where an item stands; its history is `forge_proposal_revision`."""

    __tablename__ = "forge_proposal_item"

    proposal: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_proposal.id", ondelete="RESTRICT"), primary_key=True)
    module: Mapped[str] = mapped_column(String(255), primary_key=True)
    item: Mapped[str] = mapped_column(String(255), primary_key=True)
    piece: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    current_n: Mapped[int] = mapped_column(Integer)


class ForgeProposalRevision(Base):
    """One revision of one item, append-only. **Unique per (proposal, module, item, n)**: two
    decisions made against the same revision cannot both land."""

    __tablename__ = "forge_proposal_revision"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_proposal.id", ondelete="RESTRICT"), index=True)
    module: Mapped[str] = mapped_column(String(255))
    item: Mapped[str] = mapped_column(String(255))
    n: Mapped[int] = mapped_column(Integer)
    piece: Mapped[str] = mapped_column(String(16))
    move: Mapped[str] = mapped_column(String(24))
    actor: Mapped[str] = mapped_column(String(16))
    value: Mapped[Any] = mapped_column(Json, nullable=True)
    because: Mapped[str | None] = mapped_column(Text, nullable=True)
    invocation: Mapped[str | None] = mapped_column(String(32), nullable=True)
    by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_forge_proposal_revision_once", "proposal", "module", "item", "n",
                            unique=True),)


class ForgeProposalEvent(Base):
    """What happened to the proposal itself, in order: what happened to an item is its
    revision."""

    __tablename__ = "forge_proposal_event"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    proposal: Mapped[str] = mapped_column(
        String(32), ForeignKey("forge_proposal.id", ondelete="RESTRICT"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(_one_of(ProposalEventKind, 16, "kind"))
    data: Mapped[dict] = mapped_column(Json, default=dict)
    by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (Index("ix_forge_proposal_event_order", "proposal", "seq", unique=True),)


class RuleProposal(Base):
    """A rule a model proposed from people's answers (#462), and what a person decided.

    **Stored, not recomputed**: the model is asked again for a target only when its evidence
    digest moves, so a rejected proposal stays rejected until people answer differently. `rows`
    are the new rows only, cited and narrowed by the engine; the table they join is the one in
    force when a person approves them."""

    __tablename__ = "rule_proposal"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    target_key: Mapped[str] = mapped_column(String(200), index=True)
    target: Mapped[dict] = mapped_column(Json)
    rows: Mapped[list] = mapped_column(Json, default=list)
    why: Mapped[str] = mapped_column(Text, default="")
    evidence_digest: Mapped[str] = mapped_column(String(71))
    invocation: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    """`proposed`, `approved`, `rejected`, `withdrawn`, `superseded`, `refused` (the reply failed
    the engine's checks twice) or `no_rule` (the model found no pattern)."""
    problems: Mapped[list] = mapped_column(Json, default=list)
    decided_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AnalysisData(Base):
    """An analysis's data (#511): the folders a person ticked, every file in them, the samples
    they pair into and what was measured on each. **One row per draft**, because an analysis is
    a draft; deleted with it (`deletion.delete_draft`), never cascaded.

    **The level-0 exception to invariant 15, recorded in `invariants.md`:** these columns hold
    paths and sample names on this server, so that a run can be bound to the data without a
    person typing a path. They never reach a goal, a pipeline, a log, or a column of any other
    table; a run's params are built from them when it is sent (`bindings`) and kept by Wiener.
    """

    __tablename__ = "analysis_data"

    draft_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("pipeline_draft.id", ondelete="RESTRICT"), primary_key=True)
    folders: Mapped[Any] = mapped_column(Json, nullable=False, default=list)
    scan: Mapped[Any] = mapped_column(Json, nullable=False, default=dict)
    files: Mapped[Any] = mapped_column(Json, nullable=False, default=list, deferred=True)
    """Every listed file: thousands of rows for a large analysis. **Deferred** (#592): the view
    polled every 2 s during a scan needs only its count and size, counted in the database
    (`routes.data._file_totals`); a page of files loads it."""
    samples: Mapped[Any] = mapped_column(Json, nullable=False, default=list)
    rule: Mapped[Any] = mapped_column(Json, nullable=True)
    """How file names are read into samples (`services.data.rule.Rule`); `None` is the default."""
    fixes: Mapped[Any] = mapped_column(Json, nullable=False, default=list)
    """Fixes applied on every scan, in order (`Fix`): a mate used, a sample left out."""
    unfit: Mapped[Any] = mapped_column(Json, nullable=False, default=list)
    """File names the rule did not fit, from the last scan."""
    references: Mapped[Any] = mapped_column(Json, nullable=False, default=list)
    """Study-wide files the person named, each with its type (`Reference`)."""
    columns: Mapped[Any] = mapped_column(Json, nullable=False, default=dict)
    """A person's columns: `{name: {sample: value}}`, such as condition or batch."""
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0,
                                          server_default=text("0"))
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC))
