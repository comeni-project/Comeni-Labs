"""A forge proposal's conversation over HTTP (forge plan, slice 3): the chat beside the
proposal's page. The proposal and the person's verbs on it are
`mendel_api.routes.forge_proposals`'s; these routes share its prefix and its off switch.
"""


from typing import Literal

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse
from mendel_api.refusals import REFUSES
from mendel_api.routes.forge_proposals import forge_on
from mendel_api.services import agent_record as record
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from mendel_agent import conversation, follow
from mendel_agent import forge as _forge_kind  # noqa: F401 — registers the forge's kind
from mendel_agent import forge_drafting as drafting

router = APIRouter(prefix="/forge/proposals", tags=["forge"], dependencies=[Depends(forge_on)])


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
        from mendel_api.models import AgentTurn
        from sqlalchemy import select

        rows = db.scalars(select(AgentTurn).where(AgentTurn.conversation_id == talk)
                          .order_by(AgentTurn.seq)).all()
        thread = [{"seq": t.seq, "role": t.role, "state": t.state, "text": t.text,
                   "at": t.at.isoformat()} for t in rows]
    from mendel_agent.forge import FORGE

    return ForgeConversationView(conversation_id=talk, mode=mode,
                                 working=conversation.working(turns), version=version,
                                 turns=thread,
                                 events=[FORGE.toolset.shown(e) for e in record.events(talk)])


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
    from mendel_agent.forge import FORGE

    talk = await run_in_threadpool(drafting.conversation_of, proposal_id)
    return StreamingResponse(follow.following(talk, after, follow=follow_live,
                                              shown=FORGE.toolset.shown),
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
