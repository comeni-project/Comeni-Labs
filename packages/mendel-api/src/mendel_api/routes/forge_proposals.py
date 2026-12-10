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
from mendel_forge.proposals.proposal import Proposal, ProposalEvent, State
from mendel_forge.source import SourceUnavailable
from pydantic import BaseModel, JsonValue

from mendel_api.identity import default_author
from mendel_api.refusals import REFUSES
from mendel_api.services.forge import proposals, store
from mendel_api.services.forge.store import ProposalSummary
from mendel_api.settings import settings

router = APIRouter(prefix="/forge/proposals", tags=["forge"])


class RevisionView(BaseModel):
    n: int
    move: str
    actor: str
    value: JsonValue = None
    because: str | None = None
    by: str | None = None


class ItemView(BaseModel):
    key: str
    piece: str
    status: str
    value: JsonValue = None
    registry: JsonValue = None
    """The registry's current value, when it has one: what *unchanged* is measured against."""
    revisions: list[RevisionView]


class ModuleView(BaseModel):
    module: str
    items: list[ItemView]
    waiting: int


class ProposalView(BaseModel):
    id: str
    tool: str
    reason: dict
    state: State
    modules: list[ModuleView]
    assembly: str | None
    tests: dict | None
    failure: str | None
    pull_request: int | None
    ready: list[str]
    """What stops publishing; empty when nothing does."""
    events: list[ProposalEvent]


class ProposalList(BaseModel):
    proposals: list[ProposalSummary]


class OpenProposal(BaseModel):
    kind: Literal["import", "recreate"]
    path: str
    """The nf-core module's path: `star/align`."""
    source: str = "nf-core"


class Decide(BaseModel):
    module: str
    item: str
    move: Literal["write", "approve", "change", "reject", "remove"]
    expected: int | None = None
    value: JsonValue = None
    because: str | None = None


class Close(BaseModel):
    why: str


def view(proposal: Proposal) -> ProposalView:
    modules = []
    for path in proposal.modules:
        held = proposals.registry_values(path)
        draft = proposal.drafts[path]
        modules.append(ModuleView(module=path, waiting=len(draft.unresolved()), items=[
            ItemView(key=key, piece=item.piece, status=item.status, value=item.value,
                     registry=held.get(key),
                     revisions=[RevisionView(n=r.n, move=r.move, actor=r.actor, value=r.value,
                                             because=r.because, by=r.by)
                                for r in item.revisions])
            for key, item in sorted(draft.items.items())]))
    return ProposalView(
        id=proposal.id, tool=proposal.tool, reason=proposal.reason.model_dump(mode="json"),
        state=proposal.state, modules=modules, assembly=proposal.assembly,
        tests=proposal.tests.model_dump(mode="json") if proposal.tests else None,
        failure=proposal.failure, pull_request=proposal.pull_request, ready=proposal.ready(),
        events=store.events(proposal.id))


@router.get("", operation_id="listProposals", responses=REFUSES)
def list_proposals() -> ProposalList:
    return ProposalList(proposals=store.summaries())


@router.post("", operation_id="openProposal", status_code=status.HTTP_201_CREATED,
             responses=REFUSES)
def open_proposal(body: OpenProposal) -> ProposalView:
    by = default_author()
    opened = (proposals.open_import(body.source, body.path, by) if body.kind == "import"
              else proposals.open_recreate(body.path, by))
    return view(opened)


@router.get("/{proposal_id}", operation_id="readProposal", responses=REFUSES)
def read_proposal(proposal_id: str) -> ProposalView:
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
def decide(proposal_id: str, body: Decide) -> ProposalView:
    command = Command(move=Move(body.move), actor=Actor.PERSON, item=body.item,
                      expected=body.expected, value=body.value, because=body.because,
                      by=default_author())
    return view(proposals.change(proposal_id, body.module, command))


@router.post("/{proposal_id}/accept-unchanged", operation_id="acceptUnchanged",
             responses=REFUSES)
def accept_unchanged(proposal_id: str) -> ProposalView:
    return view(proposals.accept_unchanged(proposal_id, default_author()))


@router.post("/{proposal_id}/assemble", operation_id="assembleProposal", responses=REFUSES)
def assemble(proposal_id: str) -> ProposalView:
    return view(proposals.assemble(proposal_id))


@router.post("/{proposal_id}/close", operation_id="closeProposal", responses=REFUSES)
def close(proposal_id: str, body: Close) -> ProposalView:
    return view(proposals.close(proposal_id, body.why, default_author()))
