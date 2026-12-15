"""What the forge's agent sends a model (forge plan, slice 3): door `forge_agent`.

**No lab data.** A proposal is about a module upstream and the registry's contract for it: the
module's files are nf-core's public ones, the diff is between two of its public commits, the
items are this proposal's own drafted or decided values (registry data in the making), and the
findings are the engine's checks on them. Nothing from a person's samples, runs or pipelines has
a field here; `tests/guards/test_egress.py` walks every model below to hold that.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from comeni_core.egress.base import EgressPayload
from comeni_core.spell.marks import Digest, Line, Mark, ModuleKey, Text


class AuthoringRole(StrEnum):
    """Author of a conversation turn: person or model."""

    PERSON = "person"
    MODEL = "model"


class ForgeItemStatus(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    REMOVED = "removed"
    REOPENED = "reopened"


class ForgeViewKind(StrEnum):
    PROPOSAL = "proposal"
    FILES = "files"
    DIFF = "diff"
    DRAFT = "draft"
    CHECKS = "checks"
    TEXT = "text"
    SAMPLE = "sample"


class SampleOrigin(StrEnum):
    PUBLIC = "public"
    PERSON = "person"


class ForgeFile(EgressPayload):
    """One file of a module at a commit, or its unified diff between two."""

    path: Line
    text: Text


class ForgeItemLine(EgressPayload):
    """One item of the proposal and its current value, as JSON text, with the registry's."""

    module: ModuleKey
    key: Line
    status: ForgeItemStatus = ForgeItemStatus.PROPOSED
    value: Text
    registry: Text = ""
    """The registry's current value, as JSON text; empty when it has none."""
    because: Text = ""


class ForgeFinding(EgressPayload):
    """An engine check on the draft, computed from the items and the registry."""

    item: Text
    code: Text
    says: Text


class ProposalStateView(EgressPayload):
    kind: Literal[ForgeViewKind.PROPOSAL] = ForgeViewKind.PROPOSAL
    tool: Line
    reason: Line
    state: Line
    modules: list[ModuleKey] = Field(default_factory=list)
    ready: list[Line] = Field(default_factory=list)
    """What stops publishing."""
    failure: Text = ""


class ModuleFilesView(EgressPayload):
    kind: Literal[ForgeViewKind.FILES] = ForgeViewKind.FILES
    module: ModuleKey
    files: list[ForgeFile] = Field(default_factory=list)


class ModuleDiffView(EgressPayload):
    kind: Literal[ForgeViewKind.DIFF] = ForgeViewKind.DIFF
    module: ModuleKey
    commits: list[Line] = Field(default_factory=list)
    files: list[ForgeFile] = Field(default_factory=list)


class DraftView(EgressPayload):
    kind: Literal[ForgeViewKind.DRAFT] = ForgeViewKind.DRAFT
    items: list[ForgeItemLine] = Field(default_factory=list)


class ChecksView(EgressPayload):
    kind: Literal[ForgeViewKind.CHECKS] = ForgeViewKind.CHECKS
    findings: list[ForgeFinding] = Field(default_factory=list)


class ForgeTextView(EgressPayload):
    kind: Literal[ForgeViewKind.TEXT] = ForgeViewKind.TEXT
    text: Text


ForgeView = Annotated[
    ProposalStateView | ModuleFilesView | ModuleDiffView | DraftView | ChecksView | ForgeTextView,
    Field(discriminator="kind"),
]
"""Every view a forge tool may return."""


class ForgeToolResult(EgressPayload):
    tool: Line
    ok: bool
    view: ForgeView | None = None
    refusal: Line | None = None


class ForgeTurn(EgressPayload):
    role: AuthoringRole
    content: Text


class SampleHeadView(EgressPayload):
    """The start of a file a measuring piece is drafted from (#524, slice 4): **only at the
    `forge_sample` door**. Named by its fingerprint, never its name or path; a person's own file
    was chosen by them, and is read where it lies."""

    kind: Literal[ForgeViewKind.SAMPLE] = ForgeViewKind.SAMPLE
    digest: Digest
    origin: SampleOrigin
    lines: int
    """How many lines the whole file has."""
    head: Annotated[str, Mark.SAMPLE]
    """The first 8 KB or 200 lines, whichever is smaller: a person's data."""


ForgeSampleView = Annotated[
    ProposalStateView | ModuleFilesView | ModuleDiffView | DraftView | ChecksView | ForgeTextView
    | SampleHeadView,
    Field(discriminator="kind"),
]
"""Every view a forge tool may return once a sample's start is in the conversation."""


class ForgeSampleToolResult(EgressPayload):
    tool: Line
    ok: bool
    view: ForgeSampleView | None = None
    refusal: Line | None = None


class ForgeSampleRequest(EgressPayload):
    """The forge's conversation once a tool has returned a sample's start: the `forge_agent`
    payload, and that view besides."""

    turns: list["ForgeTurn"] = Field(default_factory=list)
    results: list[ForgeSampleToolResult] = Field(default_factory=list)


class ForgeAgentRequest(EgressPayload):
    """Everything one model call of a forge turn carries, besides the fixed system prompt and the
    tool declarations: the conversation so far, and what its tools returned."""

    turns: list[ForgeTurn] = Field(default_factory=list)
    results: list[ForgeToolResult] = Field(default_factory=list)
