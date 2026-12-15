"""The agent behind `mendel_api.agent_hook` (#660): what the rest of Mendel may ask of it."""

from comeni_core.egress.agent import ResolvedView

from mendel_api.agent import chat, loop
from mendel_api.agent.build import resolve
from mendel_api.agent.tools import Nothing, ToolContext
from mendel_api.services import decisions
from mendel_api.services.forge import drafting


class BuilderAgent:
    def choices(self, session_id: str) -> list[dict]:
        return chat.choices(session_id)

    def rebuild_for_data(self, draft_id: str, who: str) -> None:
        chat.rebuild_for_data(draft_id, who)

    async def data_scanned(self, draft_id: str) -> None:
        await chat.data_scanned(draft_id)

    def start_session(self, draft_id: str, who: str) -> str:
        return loop.start_session(draft_id, who=who)

    def rebuilt_view(self, draft_id: str, session_id: str, who: str) -> ResolvedView:
        return resolve(ToolContext(draft_id=draft_id, session_id=session_id, who=who,
                                   expected_revision=decisions.revision(draft_id)), Nothing())

    async def draft_proposal(self, proposal_id: str) -> bool:
        return await drafting.draft(proposal_id)
