"""The builder's conversations, by build session (#463; forge plan, slice 0).

A build session is about one draft and holds one conversation (`conversation_id`). Turns,
queueing, withdraw, compaction and *Ask first* are the conversation service's
(`conversation.py`), for every agent kind; what is here is only the builder's way in: a session
id turned into its conversation, and the person's words with what the builder adds to them (the
console they were looking at, the decisions' revision).
"""

from secrets import token_hex

from comeni_ai.agent import AgentTransport
from comeni_core.egress.agent import AgentRequest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from mendel_api.agent import conversation as service
from mendel_api.agent.builder import BUILDER
from mendel_api.authoring.types import AgentName
from mendel_api.db import session_scope
from mendel_api.models import AgentConversation, AgentTurn, PipelineAuthoringSession
from mendel_api.services import decisions

WHO = BUILDER.who


def _existing(db, draft_id: str) -> str | None:
    return db.scalar(select(PipelineAuthoringSession.id)
                     .where(PipelineAuthoringSession.draft_id == draft_id))


def start_session(draft_id: str, *, who: str) -> str:
    """A conversation about a draft: one session per draft. Two opens at once make one: the
    unique index refuses the second insert, and it is answered with the winner's (the loser's
    conversation is removed)."""
    with session_scope() as db:
        existing = _existing(db, draft_id)
        if existing is not None:
            return existing
    session_id = token_hex(16)
    conversation_id = service.start(AgentName.BUILDER, who)
    try:
        with session_scope() as db:
            db.add(PipelineAuthoringSession(
                id=session_id, draft_id=draft_id, conversation_id=conversation_id, blueprint={},
                registry_digest="", row_version=1, created_at=service._now(),
                updated_at=service._now(), who=who))
    except IntegrityError:
        with session_scope() as db:
            db.execute(delete(AgentConversation).where(AgentConversation.id == conversation_id))
            winner = _existing(db, draft_id)
        if winner is None:
            raise
        return winner
    return session_id


def conversation_of(session_id: str) -> str:
    """The session's conversation; `KeyError` for a session that does not exist."""
    with session_scope() as db:
        found = db.scalar(select(PipelineAuthoringSession.conversation_id)
                          .where(PipelineAuthoringSession.id == session_id))
    if found is None:
        raise KeyError(session_id)
    return found


def session_of(conversation_id: str) -> str:
    """The build session holding the conversation; `KeyError` when none does."""
    with session_scope() as db:
        found = db.scalar(select(PipelineAuthoringSession.id)
                          .where(PipelineAuthoringSession.conversation_id == conversation_id))
    if found is None:
        raise KeyError(conversation_id)
    return found


def _draft_of(session_id: str) -> str:
    with session_scope() as db:
        row = db.get(PipelineAuthoringSession, session_id)
        if row is None:
            raise KeyError(session_id)
        return row.draft_id


def _next_seq(conversation_id: str) -> int:
    with session_scope() as db:
        last = db.scalar(select(func.max(AgentTurn.seq))
                         .where(AgentTurn.conversation_id == conversation_id))
    return 0 if last is None else last + 1


def person_extra(seq: int, console) -> dict:
    """What the console showed when the person spoke, kept with their words."""
    if console is None:
        return {}
    seen = console.block(seq)
    return {"console": {k: seen[k] for k in ("run", "console", "shell")}}


def add_person_turn(session_id: str, text: str, console=None, *,
                    mentions: list[str] | None = None) -> int:
    """The person's words, recorded, and the agent's turn waiting to answer them: its `seq`."""
    conversation_id = conversation_of(session_id)
    return service.add_person_turn(
        conversation_id, text, revision=decisions.revision(_draft_of(session_id)),
        mentions=mentions, extra=person_extra(_next_seq(conversation_id), console))


def run_turn(session_id: str, seq: int, transport: AgentTransport | None = None,
             resume: bool | None = None) -> str:
    return service.run_turn(conversation_of(session_id), seq, transport, resume)


def conversation(session_id: str, before: int) -> AgentRequest:
    return service.conversation(conversation_of(session_id), before)


def turn_key(session_id: str) -> int:
    return service.turn_key(conversation_of(session_id))


def answer_key(session_id: str, seq: int) -> int:
    return service.answer_key(conversation_of(session_id), seq)


def fail(session_id: str, seq: int, text: str) -> None:
    service.fail(conversation_of(session_id), seq, text)


def withdraw(session_id: str, person_seq: int) -> None:
    service.withdraw(conversation_of(session_id), person_seq)


def decline_waiting(session_id: str) -> None:
    service.decline_waiting(conversation_of(session_id))
