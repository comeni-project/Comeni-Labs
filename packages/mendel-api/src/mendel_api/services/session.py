"""What a builder session keeps beside the agent's thread (#463): the model calls it made, for
the call panel, and which AI points a draft used, for `pipeline.yml`."""

from sqlalchemy import select

from mendel_api import agent_hook
from mendel_api.db import session_scope
from mendel_api.models import AiInvocation, PipelineAuthoringSession


def calls(session_id: str) -> list[dict]:
    """The session's model calls, oldest first, with each reply (#182, #191). Fetched only when
    the page opens its call panel, never on the poll."""
    with session_scope() as db:
        found = db.get(PipelineAuthoringSession, session_id)
        if found is None:
            raise KeyError(session_id)
        rows = db.scalars(select(AiInvocation)
                          .where(AiInvocation.conversation_id == found.conversation_id)
                          .order_by(AiInvocation.started_at)).all()
        return [{"id": r.id, "purpose": r.purpose, "model": r.model, "input": r.input_tokens,
                 "output": r.output_tokens, "cached": r.cached_tokens,
                 "duration_ms": r.duration_ms, "state": r.state, "response": r.response,
                 "cleared": r.response_cleared, "reply_format": r.reply_format,
                 "at": r.started_at.isoformat()} for r in rows]


def ai_available():
    """The AI points this installation offers. Which of them a pipeline used is read from the
    pipeline itself when it is built (`blueprint.resolve`)."""
    from comeni_core.artifact.pipeline import AiPoint, AiProvenance

    from mendel_api.settings import model_access

    if model_access("builder", "agent") is None:
        return AiProvenance(available=[], used=[])
    return AiProvenance(available=[AiPoint.PROMPT, AiPoint.TIER_4], used=[AiPoint.PROMPT])


def ai_choices_for_draft(draft_id: str) -> list[dict]:
    """What the builder agent chose in a draft a session owns, and whether each was reviewed
    (#463); nothing for a hand-drawn draft."""
    with session_scope() as db:
        owned = db.scalar(select(PipelineAuthoringSession.id)
                          .where(PipelineAuthoringSession.draft_id == draft_id))
    return agent_hook.agent().choices(owned) if owned else []


def ai_for_draft(draft_id: str):
    """`ai_available` for a draft a builder session owns, or `None` for a hand-drawn one."""
    with session_scope() as db:
        owned = db.scalar(select(PipelineAuthoringSession.id)
                          .where(PipelineAuthoringSession.draft_id == draft_id))
    return ai_available() if owned else None
