"""Where `mendel-api` reaches the agent (#660): one slot, filled when the app and workers are
composed.

The agent lives in its own package, which depends on `mendel-api`; `mendel-api` cannot import it
back. These are the only calls the rest of Mendel makes into it: a draft's AI choices, a rebuild
when the data changed, a new build session, the decisions resolved as the builder resolves them,
and the forge's drafting turn. The agent's routes and jobs are its own and need none of this.

**Nothing composed is a crash, not a skipped call.** `agent()` raises `AgentNotComposed`, and the
app and the workers call `require()` at start, so a process missing its agent never starts:
two callers wrap the rebuild in a broad `except`, which would otherwise hide it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from comeni_core.egress.agent import ResolvedView


class AgentNotComposed(RuntimeError):
    """The process was started without the agent: compose it through `mendel_agent`."""


class Agent(Protocol):
    def choices(self, session_id: str) -> list[dict]:
        """What the builder chose in a session's draft, and whether each was reviewed."""
        ...

    def rebuild_for_data(self, draft_id: str, who: str) -> None:
        """Build a draft's pipeline again, because its data changed."""
        ...

    async def data_scanned(self, draft_id: str) -> None:
        """Tell the draft's conversation what a scan found, if it asked."""
        ...

    def start_session(self, draft_id: str, who: str) -> str:
        """The draft's build session, opened if it has none: its id."""
        ...

    def rebuilt_view(self, draft_id: str, session_id: str, who: str) -> ResolvedView:
        """The draft's decisions resolved once, as the builder resolves them."""
        ...

    async def draft_proposal(self, proposal_id: str) -> bool:
        """Start and queue a forge proposal's drafting turn: whether it was queued."""
        ...


_registered: Agent | None = None


def register(found: Agent) -> None:
    global _registered
    _registered = found


def agent() -> Agent:
    if _registered is None:
        raise AgentNotComposed(
            "mendel-api was started without the agent: run mendel_agent's app and workers")
    return _registered


def require() -> None:
    """At start: refuse to run without the agent."""
    agent()
