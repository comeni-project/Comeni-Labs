"""What every Mendel process composes in (#660): the agent behind `mendel_api.agent_hook`, and
the agent kinds a conversation can run (the builder registers with `loop`, the forge with
`forge`). The app, the worker and the AI worker each call `compose()` before they serve."""

from mendel_api import agent_hook

from mendel_agent import forge, loop  # noqa: F401 — importing them registers their kinds
from mendel_agent.hook import BuilderAgent


def compose() -> None:
    agent_hook.register(BuilderAgent())
