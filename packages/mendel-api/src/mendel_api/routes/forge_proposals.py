"""`/forge/proposals`: the forge's proposals (forge plan, slice 2a).

The dashboard lists them; a proposal's page reads one, with what changed upstream, and the
person's verbs act on it. Every verb is a person's, recorded by name. Nothing here publishes or
merges: those stay with the pull request's verbs.
"""

from typing import Literal

from comeni_core.diagnostics import coded
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from mendel_forge.history import ModuleDiff
from mendel_forge.nfcore.history import NfCoreHistory
from mendel_forge.proposals.draft import Actor, Command, Move, Refused
from mendel_forge.proposals.proposal import Proposal, ProposalEvent
from mendel_forge.source import SourceUnavailable
from pydantic import BaseModel, JsonValue
from starlette.concurrency import run_in_threadpool

from mendel_api import agent_hook
from mendel_api.agent import conversation, follow
from mendel_api.agent import forge as _forge_kind  # noqa: F401 — registers the forge's kind
from mendel_api.identity import default_author
from mendel_api.refusals import REFUSES
from mendel_api.services import agent_record as record
from mendel_api.services.forge import drafting, proposals, publishing, samples, store, testing
from mendel_api.services.forge.store import ProposalSummary
from mendel_api.settings import settings


def forge_on() -> None:
    """**Off unless switched on** (forge plan, slice 4): every route refuses, coded, while the
    forge is off, so nothing of it runs and the API's shape stays the same either way."""
    if not settings.forge:
        raise HTTPException(status_code=409, detail=coded(
            "MF0537", "the forge is switched off: start Comeni with COMENI_FORGE=on"))


router = APIRouter(prefix="/forge/proposals", tags=["forge"], dependencies=[Depends(forge_on)])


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


class ForgePieceView(BaseModel):
    kind: str
    id: str
    """For a tool, the nf-core module's path: `star/align`."""
    items: list[ForgeItemView]
    waiting: int


class ForgeProposalView(BaseModel):
    id: str
    subject: str
    """The tool for a tool proposal, the piece's id otherwise."""
    reason: dict
    state: str
    pieces: list[ForgePieceView]
    assembly: str | None
    tests: dict | None
    failure: str | None
    pull_request: int | None
    ready: list[str]
    """What stops publishing; empty when nothing does."""
    read_own: bool = False
    """The assistant read a file of your own: publishing asks you to confirm none of its data is
    in the change (`MF0543`)."""
    events: list[ProposalEvent]


class ForgeProposalList(BaseModel):
    proposals: list[ProposalSummary]


class OpenForgeProposal(BaseModel):
    kind: Literal["import", "recreate"]
    piece: str = "tool"
    """The kind of piece; one the forge does not draft is refused (`MF0538`)."""
    path: str | None = None
    """A tool's nf-core module path: `star/align`."""
    source: str = "nf-core"
    id: str | None = None
    """Any other kind's id: `bed`."""
    spec: dict | None = None
    """A new measuring piece's declared fields; the forge scaffolds the rest."""
    items: dict[str, str] | None = None
    """A new measuring piece's files as items, all the person's (`comeni-forge propose`)."""


class DecideForgeItem(BaseModel):
    ref: str
    """The piece, `<kind>:<id>`: `tool:star/align`."""
    item: str
    move: Literal["write", "approve", "change", "reject", "remove"]
    expected: int | None = None
    value: JsonValue = None
    because: str | None = None


class CloseForgeProposal(BaseModel):
    why: str


def view(proposal: Proposal) -> ForgeProposalView:
    pieces = []
    for piece in proposal.pieces:
        held = proposals.held_values(piece)
        draft = proposal.drafts[str(piece)]
        pieces.append(ForgePieceView(kind=piece.kind.value, id=piece.id,
                                     waiting=len(draft.unresolved()), items=[
            ForgeItemView(key=key, piece=item.piece, status=item.status, value=item.value,
                     registry=held.get(key),
                     revisions=[ForgeRevisionView(n=r.n, move=r.move, actor=r.actor, value=r.value,
                                             because=r.because, by=r.by)
                                for r in item.revisions])
            for key, item in sorted(draft.items.items())]))
    return ForgeProposalView(
        id=proposal.id, subject=proposal.subject,
        reason=proposal.reason.model_dump(mode="json"),
        state=proposal.state, pieces=pieces, assembly=proposal.assembly,
        tests=proposal.tests.model_dump(mode="json") if proposal.tests else None,
        failure=proposal.failure, pull_request=proposal.pull_request, ready=proposal.ready(),
        read_own=samples.read_own(proposal.id), events=store.events(proposal.id))


@router.get("", operation_id="listProposals", responses=REFUSES)
def list_proposals() -> ForgeProposalList:
    return ForgeProposalList(proposals=store.summaries())


@router.post("", operation_id="openProposal", status_code=status.HTTP_201_CREATED,
             responses=REFUSES)
async def open_proposal(body: OpenForgeProposal) -> ForgeProposalView:
    """Open it, and start the forge's drafting turn: the agent drafts everything, assembles and
    queues the tests, and the proposal then waits on a person."""
    by = default_author()
    opened = await run_in_threadpool(
        lambda: proposals.open_any(body.kind, body.piece, by, path=body.path, source=body.source,
                                   id=body.id, as_person=True,
                                   spec=body.spec, items=body.items))
    await agent_hook.agent().draft_proposal(opened.id)
    return await run_in_threadpool(view, store.load(opened.id))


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
    return view(proposals.change(proposal_id, body.ref, command))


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


class PublishForgeProposal(BaseModel):
    no_own_data: bool = False
    """You confirm that none of your own data is in the change: asked when the assistant read a
    file of your own."""


@router.post("/{proposal_id}/publish", operation_id="publishProposal",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def publish_proposal(proposal_id: str,
                           body: PublishForgeProposal | None = None) -> ForgeProposalView:
    """Queue opening its pull request: refused unless every item is decided and the tests
    passed on the current assembly, while another forge pull request is open, and, when the
    assistant read a file of your own, until you confirm none of its data is in it."""
    confirmed = body is not None and body.no_own_data
    await publishing.start(proposal_id, default_author() if confirmed else None)
    return view(store.load(proposal_id))


@router.post("/{proposal_id}/merge", operation_id="mergeProposal",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def merge_proposal(proposal_id: str) -> ForgeProposalView:
    """A person's click: refused unless the registry's checks are green."""
    await publishing.approve(proposal_id, default_author())
    return view(store.load(proposal_id))



# --- The conversation with the forge's agent --------------------------------------------------

class AddForgeSample(BaseModel):
    url: str | None = None
    """A public file's https address (nf-core's test-datasets, say): fetched and kept by its
    fingerprint, it becomes a fixture. Nothing is uploaded."""
    path: str | None = None
    """A file of your own, where it lies under a data folder, with `own`."""
    own: bool = False


@router.get("/{proposal_id}/samples", operation_id="listForgeSamples", responses=REFUSES)
def list_samples(proposal_id: str) -> list[samples.SampleView]:
    store.load(proposal_id)
    return samples.listed(proposal_id)


@router.post("/{proposal_id}/samples", operation_id="addForgeSample",
             status_code=status.HTTP_201_CREATED, responses=REFUSES)
def add_sample(proposal_id: str, body: AddForgeSample) -> samples.SampleView:
    """A public file fetched from its address and kept by its fingerprint, or a file of your own
    read where it lies."""
    by = default_author()
    if body.own:
        if not body.path:
            raise Refused(coded("MF0542", "name your file by its path"))
        return samples.mark_own(proposal_id, body.path, by)
    if not body.url or not body.url.startswith("https://"):
        raise Refused(coded("MF0542", "a public sample is named by its https:// address"))
    name = body.url.rsplit("/", 1)[-1].split("?", 1)[0] or "sample"
    return samples.add_public(proposal_id, name, samples.fetch(body.url), by)


@router.delete("/{proposal_id}/samples/{digest}", operation_id="removeForgeSample",
               status_code=status.HTTP_204_NO_CONTENT, responses=REFUSES)
def remove_sample(proposal_id: str, digest: str) -> None:
    """A stale or wrong sample taken off; a file of your own is untouched where it lies."""
    samples.remove(proposal_id, digest)


@router.post("/{proposal_id}/record", operation_id="recordForgeExpected", responses=REFUSES)
def record_expected(proposal_id: str) -> ForgeProposalView:
    """Each public sample with no expected report gets one from a run, proposed for you to read."""
    return view(proposals.record(proposal_id))


class ForgeConversationView(BaseModel):
    """The proposal's conversation, as the chat beside it draws it."""

    conversation_id: str
    mode: str
    working: bool
    version: int
    turns: list[dict]
    events: list[dict]


class SayToForge(BaseModel):
    text: str
    mentions: list[str] = []


class ForgeSaid(BaseModel):
    seq: int
    queued: bool


class ForgePermission(BaseModel):
    allow: bool


class ForgeMode(BaseModel):
    mode: Literal["review_after", "ask_first"]


def _conversation(proposal_id: str) -> ForgeConversationView:
    from mendel_api.db import session_scope
    from mendel_api.models import AgentConversation

    talk = drafting.conversation_of(proposal_id)
    turns = conversation.turn_states(talk)
    with session_scope() as db:
        row = db.get(AgentConversation, talk)
        mode, version = row.mode, row.row_version
    with session_scope() as db:
        from sqlalchemy import select

        from mendel_api.models import AgentTurn

        rows = db.scalars(select(AgentTurn).where(AgentTurn.conversation_id == talk)
                          .order_by(AgentTurn.seq)).all()
        thread = [{"seq": t.seq, "role": t.role, "state": t.state, "text": t.text,
                   "at": t.at.isoformat()} for t in rows]
    return ForgeConversationView(conversation_id=talk, mode=mode,
                                 working=conversation.working(turns), version=version,
                                 turns=thread, events=record.events(talk))


@router.get("/{proposal_id}/conversation", operation_id="readForgeConversation",
            responses=REFUSES)
async def read_conversation(proposal_id: str) -> ForgeConversationView:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    await conversation.sweep(talk)
    return await run_in_threadpool(_conversation, proposal_id)


@router.get("/{proposal_id}/events/stream", operation_id="followForgeEvents",
            response_class=StreamingResponse)
async def follow_events(proposal_id: str, after: int = -1,
                        follow_live: bool = True) -> StreamingResponse:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    return StreamingResponse(follow.following(talk, after, follow=follow_live),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/{proposal_id}/messages", operation_id="sayToForge",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def say(proposal_id: str, body: SayToForge) -> ForgeSaid:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    seq, queued = await conversation.say(talk, body.text, mentions=body.mentions)
    return ForgeSaid(seq=seq, queued=queued)


@router.post("/{proposal_id}/stop", operation_id="stopForgeTurn",
             status_code=status.HTTP_202_ACCEPTED)
async def stop(proposal_id: str) -> None:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    await run_in_threadpool(record.request_stop, talk)


@router.post("/{proposal_id}/turns/{seq}/permission", operation_id="permitForgeTurn",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def permit(proposal_id: str, seq: int, body: ForgePermission) -> ForgeSaid:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    return ForgeSaid(seq=seq, queued=await conversation.permit(talk, seq, body.allow))


@router.post("/{proposal_id}/mode", operation_id="setForgeMode",
             status_code=status.HTTP_204_NO_CONTENT, responses=REFUSES)
async def set_mode(proposal_id: str, body: ForgeMode) -> None:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    await run_in_threadpool(conversation.set_mode, talk, body.mode)


@router.post("/{proposal_id}/turns/{seq}/retry", operation_id="retryForgeTurn",
             status_code=status.HTTP_202_ACCEPTED, responses=REFUSES)
async def retry(proposal_id: str, seq: int) -> ForgeSaid:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    return ForgeSaid(seq=seq, queued=await conversation.retry(talk, seq))


@router.delete("/{proposal_id}/turns/{seq}", operation_id="withdrawForgeMessage",
               status_code=status.HTTP_204_NO_CONTENT, responses=REFUSES)
async def withdraw(proposal_id: str, seq: int) -> None:
    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    await run_in_threadpool(conversation.withdraw, talk, seq)
