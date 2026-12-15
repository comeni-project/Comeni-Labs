"""The record of a conversation: a closed set of events, in order.

One record serves three readers: the model's history is built from it (`history`), a screen
draws it, and a replay reads it back. Text streamed while the model writes is not an event: it is
sent live through `Sink.delta` and recorded once, whole, as `Text`. The caller's store gives each
event its place (`seq`); an event carries only the turn it belongs to.
"""

from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class EventKind(StrEnum):
    SAID = "said"
    TEXT = "text"
    THOUGHT = "thought"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    CARD = "card"
    COMPACTION = "compaction"
    USAGE = "usage"
    TURN_END = "turn_end"


class TurnEnd(StrEnum):
    """Why a turn ended. `asked` and `waiting` wait on the person; the others are final."""

    ANSWERED = "answered"
    ASKED = "asked"
    WAITING = "waiting"
    STOPPED = "stopped"
    LIMIT = "limit"
    FAILED = "failed"


class _Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    turn: int


class Said(_Event):
    """The person's words. `mentions` are ids of things they pointed at; `extra` is what the
    caller attached beside the words (Run → Console's last lines) for its own renderer."""

    kind: Literal[EventKind.SAID] = EventKind.SAID
    text: str
    mentions: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)


class Text(_Event):
    """What the agent wrote, whole."""

    kind: Literal[EventKind.TEXT] = EventKind.TEXT
    text: str


class Thought(_Event):
    """A provider's summary of the model's reasoning, and how long it took."""

    kind: Literal[EventKind.THOUGHT] = EventKind.THOUGHT
    text: str
    ms: int | None = None


class ToolCalled(_Event):
    """One call the model made. `note` is what the caller says about it (a label, a step)."""

    kind: Literal[EventKind.TOOL_CALL] = EventKind.TOOL_CALL
    call_id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    note: dict[str, Any] = Field(default_factory=dict)


class ToolReturned(_Event):
    """A call's result: its typed view as JSON, or the coded refusal."""

    kind: Literal[EventKind.TOOL_RESULT] = EventKind.TOOL_RESULT
    call_id: str
    name: str
    ok: bool
    view: dict[str, Any] | None = None
    refusal: str | None = None
    note: dict[str, Any] = Field(default_factory=dict)


class Card(_Event):
    """Something a tool asked the screen to show: its kind (`question`, `command`, …) and body."""

    kind: Literal[EventKind.CARD] = EventKind.CARD
    card: str
    body: dict[str, Any] = Field(default_factory=dict)


class Compacted(_Event):
    """A summary standing in for turns `first`..`last`, with the tokens before and after."""

    kind: Literal[EventKind.COMPACTION] = EventKind.COMPACTION
    summary: str
    first: int
    last: int
    before: int | None = None
    after: int | None = None


class Used(_Event):
    """One model call's tokens, and the model's context window when known."""

    kind: Literal[EventKind.USAGE] = EventKind.USAGE
    input: int | None = None
    output: int | None = None
    cached: int | None = None
    window: int | None = None


class Ended(_Event):
    """The turn is over: why, and the code and words for a failure."""

    kind: Literal[EventKind.TURN_END] = EventKind.TURN_END
    reason: TurnEnd
    code: str | None = None
    text: str = ""


Event = Annotated[
    Said | Text | Thought | ToolCalled | ToolReturned | Card | Compacted | Used | Ended,
    Field(discriminator="kind"),
]
