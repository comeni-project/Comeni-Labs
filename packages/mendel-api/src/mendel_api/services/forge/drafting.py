"""A proposal's conversation, and the turn that drafts it (forge plan, slice 3).

Opening a proposal starts a turn the system says for the person: "Draft this import", or "Draft
this update". The forge's agent drafts everything, assembles, queues the tests, and ends with a
summary; the proposal then waits on a person. The turn runs as *review after* whatever the
conversation's mode: its writes are proposals that wait for a person anyway.
"""

from mendel_forge.pieces import kind_of
from mendel_forge.proposals.proposal import Proposal, Update

from mendel_api.agent import conversation
from mendel_api.authoring.types import AgentName
from mendel_api.db import session_scope
from mendel_api.models import ForgeProposal
from mendel_api.services.forge import store


def opening(proposal: Proposal) -> str:
    """What the system says to start the drafting turn."""
    modules = ", ".join(p.id for p in proposal.pieces)
    measuring = [p for p in proposal.pieces if p.kind.value != "tool"]
    if measuring:
        slots = [f"{k}" for p in measuring for k, item in proposal.drafts[str(p)].items.items()
                 if isinstance(item.value, str) and "# TODO(" in item.value]
        named = ", ".join(str(kind_of(p.kind).place(p)) for p in measuring)
        if slots:
            return (f"Draft {named}: write the TODO slots in {', '.join(sorted(slots))}, read "
                    "the checks, assemble and queue the tests.")
        return (f"Draft {named} again: read its files and the checks, propose what should "
                "change, assemble and queue the tests.")
    if isinstance(proposal.reason, Update):
        moved = "; ".join(f"{c.module} {c.held[:8]} → {c.upstream[:8]}"
                          for c in proposal.reason.changes)
        return (f"Draft this update of {proposal.subject}: upstream moved ({moved}). "
                "Read the diff, revise only what it affects, assemble and queue the tests.")
    if proposal.reason.kind == "recreate":
        return (f"Draft {modules} again: compare the module with the registry's contract, "
                "propose what differs, assemble and queue the tests.")
    return (f"Draft this import of {modules}: propose the whole contract, assemble and queue "
            "the tests.")


def conversation_of(proposal_id: str) -> str:
    """The proposal's conversation, made on first ask."""
    with session_scope() as db:
        row = db.get(ForgeProposal, proposal_id)
        if row is None:
            raise KeyError(proposal_id)
        if row.conversation_id:
            return row.conversation_id
    made = conversation.start(AgentName.FORGE, "forge")
    with session_scope() as db:
        db.get(ForgeProposal, proposal_id).conversation_id = made
    return made


def start(proposal_id: str) -> tuple[str, int]:
    """The drafting turn, recorded and waiting for its job: (conversation, turn)."""
    proposal = store.load(proposal_id)
    talk = conversation_of(proposal_id)
    seq = conversation.add_person_turn(talk, opening(proposal), revision=0,
                                       extra={"opened_by": "forge"})
    return talk, seq


async def draft(proposal_id: str) -> bool:
    """Start and queue the drafting turn: whether it was queued."""
    talk, seq = start(proposal_id)
    return await conversation.queue(talk, seq)
