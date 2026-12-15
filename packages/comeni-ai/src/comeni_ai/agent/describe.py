"""An agent is a description: who it is, its prompt, its door, its model, its tools, its commands.

A new agent is a new description, not a new loop (the shape Wiener's runners have, `KINDS`). How
an agent's tool context is made is the caller's, so it stays beside the description, not in it.
"""

from dataclasses import dataclass, field
from pathlib import Path

from comeni_ai.agent.tools import Toolset


@dataclass(frozen=True)
class AgentDescription:
    name: str
    who: str
    """The actor its writes are recorded as."""
    door: str
    """The declared egress door its model calls cross."""
    purpose: tuple[str, str]
    """The (agent, purpose) its model is chosen by."""
    prompt_path: Path
    prompt_id: str
    prompt_version: str
    toolset: Toolset
    commands: tuple[str, ...] = field(default_factory=tuple)
    """The `/` commands its chat offers, besides the core's `compact`."""

    def prompt(self) -> str:
        return self.prompt_path.read_text()
