"""What an agent is to the conversation service (forge plan, slice 0): an `AgentKind`, and the
`Subject` each of its conversations is about.

The service (`conversation.py`) runs turns, records them, queues them, withdraws, compacts, waits
under *Ask first* and resumes, and knows nothing of builds or forges. What differs per agent is
here: the kind says what the agent is (its description, door hooks, the words its failures use)
and makes the subject; the subject says what a turn works on and what it changed. The builder's
draft is the first subject (`draft.py`); a forge proposal is the next.

New agents are a description, a subject class and a `register` call: no branching on the agent
anywhere in the service.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from comeni_ai.agent.describe import AgentDescription
from comeni_ai.agent.events import Event, Said, TurnEnd
from comeni_core.egress.agent import AgentRequest
from mendel_api.authoring.types import AgentName


@dataclass(frozen=True)
class Mark:
    """What a subject noted before a turn, handed back to it after the turn."""

    data: dict


class Subject(Protocol):
    """What one conversation is about, as its turns see it."""

    def revision(self) -> int:
        """The subject's revision now: stored on each turn as what it was composed against."""

    def tool_context(self, who: str, call: Callable[[], str | None]) -> object:
        """What the kind's tools are called with this turn, acting as `who`. `call` answers the
        model call that asked for the tool running now (`ai_invocation.id`), recorded before its
        tools run: an AI write keeps it, so its choice names the call that made it."""

    def annotate(self) -> Callable:
        """The hook that notes what each tool call is doing and what it touched."""

    def before_turn(self) -> Mark:
        """Note what the turn may change, before it runs."""

    def after_turn(self, sink, seq: int, mark: Mark, ended: TurnEnd) -> None:
        """After the turn, however it ended: say what it changed, mend what a failure left."""


@dataclass(frozen=True)
class AgentKind:
    name: AgentName
    title: str
    """What the person calls it, in the service's words: "the builder"."""
    description: AgentDescription
    kept: Callable[[Event], Event]
    """What the record keeps of an event (the live turn sees it whole)."""
    admit: Callable[[Sequence[Event]], None]
    """The door's check, before every model call."""
    person: Callable[[Said], str]
    """The person's words as the model reads them."""
    request_of: Callable[[Sequence[Event]], AgentRequest]
    """The record as the door's declared payload."""
    subject: Callable[[str], Subject]
    """The subject of the conversation with this id."""


KINDS: dict[str, AgentKind] = {}


def register(kind: AgentKind) -> AgentKind:
    KINDS[kind.name.value] = kind
    return kind


def kind_of(agent: str) -> AgentKind:
    try:
        return KINDS[agent]
    except KeyError:
        raise LookupError(f"no agent kind {agent!r} is registered; import its module first") \
            from None
