"""`/forge/proposals`: the forge's proposals (forge plan, slice 2a).

The dashboard lists them; a proposal's page reads one, with what changed upstream, and the
person's verbs act on it. Every verb is a person's, recorded by name. Nothing here publishes or
merges: those stay with the pull request's verbs.
"""

from typing import Literal

from fastapi import APIRouter, status
from mendel_forge.history import ModuleDiff
from mendel_forge.nfcore.history import NfCoreHistory
from mendel_forge.proposals.draft import Actor, Command, Move
from mendel_forge.proposals.proposal import Proposal, ProposalEvent
from mendel_forge.source import SourceUnavailable
from pydantic import BaseModel, JsonValue

from mendel_api.identity import default_author
from mendel_api.refusals import REFUSES
from mendel_api.services.forge import proposals, publishing, store, testing
from mendel_api.services.forge.store import ProposalSummary
from mendel_api.settings import settings

router = APIRouter(prefix="/forge/proposals", tags=["forge"])


class ForgeRevisionView(BaseModel):
    n: int
    move: str
    actor: str
    value: JsonValue = None
    because: str | None = None
    by: str | None = None


class ForgeItemView(BaseModel):
    key: str
    piece: str
    status: str
    value: JsonValue = None
    registry: JsonValue = None
    """The registry's current value, when it has one: what *unchanged* is measured against."""
    revisions: list[ForgeRevisionView]


class ForgeModuleView(BaseModel):
    module: str
    items: list[ForgeItemView]
    waiting: int


class ForgeProposalView(BaseModel):
    id: str
    tool: str
    reason: dict
    state: str
    modules: list[ForgeModuleView]
    assembly: str | None
    tests: dict | None
    failure: str | None
    pull_request: int | None
    ready: list[str]
    """What stops publishing; empty when nothing does."""
    events: list[ProposalEvent]


class ForgeProposalList(BaseModel):
    proposals: list[ProposalSummary]


class OpenForgeProposal(BaseModel):
    kind: Literal["import", "recreate"]
    path: str
    """The nf-core module's path: `star/align`."""
    source: str = "nf-core"


class DecideForgeItem(BaseModel):
    module: str
    item: str
    move: Literal["write", "approve", "change", "reject", "remove"]
    expected: int | None = None
    value: JsonValue = None
    because: str | None = None


class CloseForgeProposal(BaseModel):
    why: str


def view(proposal: Proposal) -> ForgeProposalView:
    modules = []
    for path in proposal.modules:
        held = proposals.registry_values(path)
        draft = proposal.drafts[path]
        modules.append(ForgeModuleView(module=path, waiting=len(draft.unresolved()), items=[
            ForgeItemView(key=key, piece=item.piece, status=item.status, value=item.value,
                     registry=held.get(key),
                     revisions=[ForgeRevisionView(n=r.n, move=r.move, actor=r.actor, value=r.value,
                                             because=r.because, by=r.by)
                                for r in item.revisions])
            for key, item in sorted(draft.items.items())]))
    return ForgeProposalView(
        id=proposal.id, tool=proposal.tool, reason=proposal.reason.model_dump(mode="json"),
        state=proposal.state, modules=modules, assembly=proposal.assembly,
        tests=proposal.tests.model_dump(mode="json") if proposal.tests else None,
        failure=proposal.failure, pull_request=proposal.pull_request, ready=proposal.ready(),
        events=store.events(proposal.id))


@router.get("", operation_id="listProposals", responses=REFUSES)
def list_proposals() -> ForgeProposalList:
    return ForgeProposalList(proposals=store.summaries())


@router.post("", operation_id="openProposal", status_code=status.HTTP_201_CREATED,
             responses=REFUSES)
def open_proposal(body: OpenForgeProposal) -> ForgeProposalView:
    by = default_author()
    opened = (proposals.open_import(body.source, body.path, by) if body.kind == "import"
              else proposals.open_recreate(body.path, by))
    return view(opened)


@router.get("/{proposal_id}", operation_id="readProposal", responses=REFUSES)
def read_proposal(proposal_id: str) -> ForgeProposalView:
    return view(store.load(proposal_id))


@router.get("/{proposal_id}/upstream", operation_id="readProposalUpstream", responses=REFUSES)
def read_upstream(proposal_id: str) -> list[ModuleDiff]:
    """What changed upstream, module by module, for an update; empty for an import or when the
    clone cannot say (the proposal page then shows the module's files)."""
    proposal = store.load(proposal_id)
    history = NfCoreHistory(settings.forge_cache / "nf-core-modules")
    out = []
    for change in getattr(proposal.reason, "changes", ()):
        try:
            out.append(history.diff(change.module, change.held, change.upstream))
        except SourceUnavailable:
            continue
    return out


@router.post("/{proposal_id}/items", operation_id="decideProposalItem", responses=REFUSES)
def decide(proposal_id: str, body: DecideForgeItem) -> ForgeProposalView:
    command = Command(move=Move(body.move), actor=Actor.PERSON, item=body.item,
                      expected=body.expected, value=body.value, because=body.because,
                      by=default_author())
    return view(proposals.change(proposal_id, body.module, command))


@router.post("/{proposal_id}/accept-unchanged", operation_id="acceptUnchanged",
             responses=REFUSES)
def accept_unchanged(proposal_id: str) -> ForgeProposalView:
    return view(proposals.accept_unchanged(proposal_id, default_author()))


@router.post("/{proposal_id}/assemble", operation_id="assembleProposal", responses=REFUSES)
def assemble(proposal_id: str) -> ForgeProposalView:
    return view(proposals.assemble(proposal_id))


@router.post("/{proposal_id}/close", operation_id="closeProposal", responses=REFUSES)
def close(proposal_id: str, body: CloseForgeProposal) -> ForgeProposalView:
    return view(proposals.close(proposal_id, body.why, default_author()))


@router.post("/{proposal_id}/test", operation_id="testProposal",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def test_proposal(proposal_id: str) -> ForgeProposalView:
    """Queue the current assembly's tests in Wiener."""
    await testing.start(proposal_id)
    return view(store.load(proposal_id))


@router.post("/{proposal_id}/publish", operation_id="publishProposal",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def publish_proposal(proposal_id: str) -> ForgeProposalView:
    """Queue opening its pull request: refused unless every item is decided and the tests
    passed on the current assembly, and while another forge pull request is open."""
    await publishing.start(proposal_id)
    return view(store.load(proposal_id))


@router.post("/{proposal_id}/merge", operation_id="mergeProposal",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def merge_proposal(proposal_id: str) -> ForgeProposalView:
    """A person's click: refused unless the registry's checks are green."""
    await publishing.approve(proposal_id, default_author())
    return view(store.load(proposal_id))
