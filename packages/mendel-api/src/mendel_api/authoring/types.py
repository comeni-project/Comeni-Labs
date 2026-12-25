"""What a builder conversation is made of: turns, their blocks, and the facts it gathers.

**This module holds no behaviour.** It is the vocabulary the browser, the service layer and the
agent all read (#463).

Three rules run through everything below, each written down because the alternative is what a
protocol drifts into:

1. **A state is named, never inferred from an absent field.** `pending` and `failed` are two
   members of one enum, not two nullable timestamps.
2. **Every interactive thing has a stable id, and the browser posts the id.** That is what makes
   an answer outside the offered set checkable at the boundary instead of trusted afterwards.
3. **Prose is bounded and everything else is typed.** An unbounded string in a protocol becomes
   an unbounded string in a prompt.
"""

from enum import StrEnum
from typing import Annotated, Literal, Self

from comeni_core.spell.marks import HumanParamValue
from pydantic import BaseModel, ConfigDict, Field, model_validator

# Long enough for a paragraph explaining a choice, short enough that nobody pastes a file into
# it. `comeni_ai.choice.WHY_LIMIT` bounds the same kind of string for the same reason.
PROSE_LIMIT = 2000

Prose = Annotated[str, Field(max_length=PROSE_LIMIT)]
"""Bounded human-readable text inside the protocol.

Deliberately **not** `comeni_core`'s `Text`: that alias marks a string as crossing an egress
door, and most of what is below never leaves this machine. A block rendered in the browser and a
string sent to a provider are different claims, and marking both the same way would make the
egress guard's allowlist meaningless by flooding it.
"""


class TurnState(StrEnum):
    """Whether an assistant turn has landed.

    A user turn appears immediately and its answer arrives later, so the transcript holds a turn
    that exists and has no content yet. Two booleans would make `pending and failed`
    representable; three members do not.
    """

    PENDING = "pending"
    ANSWERED = "answered"
    FAILED = "failed"
    WAITING = "waiting"
    """The turn holds changes for the person to allow or deny (*Ask first*, step 2 slice 5)."""


class AgentName(StrEnum):
    """Which agent a conversation is with (forge plan, slice 0): the builder, or the forge."""

    BUILDER = "builder"
    FORGE = "forge"


class AgentMode(StrEnum):
    """How a conversation's agent changes the pipeline (step 2, slice 5)."""

    REVIEW_AFTER = "review_after"
    """It changes, and every AI choice is flagged for review: the default."""
    ASK_FIRST = "ask_first"
    """It asks before each change, on a card the person allows or denies."""


class Purpose(StrEnum):
    """Which of the builder's calls an `ai_invocation` row records — one member per committed
    prompt id. Here rather than in `services.authoring_ai` (which re-exports it) so `models.py`
    can build its CHECK without an import cycle (issue 274).

    **Scoped by `agent`, not spelled to be globally unique.** The forge declares a `chat` purpose
    too, and `agent='builder' AND purpose='chat'` is what tells them apart, which is precisely
    what that column is for. Inventing `builder_chat` here would put the agent name in two
    columns and let them disagree.
    """

    GOAL = "goal"
    FAMILY = "family"
    CHAT = "chat"
    TIER4 = "tier4"
    AGENT = "agent"
    """The builder agent's loop (#463): every model call of an agent turn."""
    COMPACTION = "compaction"
    """The builder agent's conversation summarised (step 2, slice 4): older turns once."""
    GAP = "gap"
    ASK = "ask"
    READBACK = "readback"
    CHARACTERISE_FAMILY = "characterise_family"
    CHARACTERISE = "characterise"

    @property
    def words(self) -> str:
        """What the call was for, as the call panel says it (audit 4, X15)."""
        return _PURPOSE_WORDS[self]


_PURPOSE_WORDS: dict[Purpose, str] = {
    Purpose.GOAL: "reading your request",
    Purpose.FAMILY: "choosing the kind of result",
    Purpose.CHAT: "answering you",
    Purpose.TIER4: "choosing between tools",
    Purpose.AGENT: "working on your pipeline",
    Purpose.COMPACTION: "summing up the conversation",
    Purpose.GAP: "reading your reply",
    Purpose.ASK: "phrasing a question",
    Purpose.READBACK: "writing the read-back",
    Purpose.CHARACTERISE_FAMILY: "describing a kind of data",
    Purpose.CHARACTERISE: "describing your data",
}
assert set(_PURPOSE_WORDS) == set(Purpose), "a purpose with no words"


class TurnRole(StrEnum):
    """Who wrote a turn of the conversation, as stored (issue 274).

    `AuthoringRole` (door 5's payload) says person or *model*; the stored turn says assistant.
    They are different spellings for different places and stay apart.
    """

    PERSON = "person"
    ASSISTANT = "assistant"


class _Shape(BaseModel):
    """Closed and immutable, for `EgressPayload`'s reasons one layer up.

    `extra="forbid"` so a field cannot be added at runtime — the shape a reviewer read is the
    shape that travels. `frozen=True` so a block handed to the reducer cannot be edited into a
    different block by whoever holds it.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)


class FactKind(StrEnum):
    INPUT = "input"
    MEASUREMENT = "measurement"


class FactSource(StrEnum):
    """Where a fact came from, which is what the goal card and the tier-3 premise show."""

    MEASURED = "measured"  # an inspector read the file (14.7.6)
    MODEL_READ = "model_read"  # the characteriser read it (14.7.7)
    PERSON_SAID = "person_said"  # the person stated it
    OPEN = "open"  # nobody knows; the tiers carry it as tier 4
    VARIES = "varies"  # the person said it differs between samples (#466)


class KnownFact(_Shape):
    """One thing gathering learned, and who it came from. Nothing is guessed (protocol rule 5)."""

    kind: FactKind
    subject: str = Field(min_length=1, max_length=128)
    """A type id for an input, a measurement id for a measurement."""
    value: HumanParamValue | list[HumanParamValue] | None = None
    states: list[str] = []
    source: FactSource
    sample: str | None = Field(default=None, max_length=64)
    pieces: list[str] = []
    """The inspector pieces that measured it, `fastq@1.0.0` then `read_length@1.0.0` (#134).
    Empty for anything a person said."""
    evidence: dict[str, int | float] | None = None
    """How much they read, counts only. Session state, not a door payload: the goal gets the
    typed `Evidence`, which holds only the counts it declares."""
    coverage: Literal["head", "all"] | None = None
    """How much of the data it was measured on (#465): `head` for part of it."""
    heard: Prose | None = None
    """The person's own words it was taken from, when a model heard it (Part I.0 §5.4): shown on
    the goal card so a misreading (*"not paired-end"*) is caught there. Session state only."""

    @model_validator(mode="after")
    def _open_has_no_value(self) -> Self:
        if self.source is FactSource.OPEN and self.value is not None:
            raise ValueError("an open fact has no value: nobody knows it")
        if self.source is FactSource.VARIES and self.value is not None:
            raise ValueError("a fact that differs between samples has no one value")
        return self


class Reason(_Shape):
    """One line of why a question is asked, and where it comes from (Part I.1)."""

    text: Prose
    detail: Prose | None = None
    """A tool's declared description, or a rule's citation."""


class Explanation(_Shape):
    """What a question is about and why it is asked: `what` is curated (the registry's
    `explain`), the rest the engine's, derived from the gap walk (Part I.1 §4). I.3 hands the same
    fields to the AI as its sources."""

    name: Prose
    what: Prose | None = None
    needed: list[Reason] = []
    reads: Literal["steps", "rule"] | None = None
    """How `needed` reads: the steps that can read an input, or the rule a measurement decides."""
    settles: list[Prose] = []
    """For an input: what a sample of it would answer, by name, among the questions still open."""
    read_by: Literal["inspector", "ai"] | None = None
    """Who would read a sample of it: an inspector, the AI, or nothing here."""
    files: int = 1
    """The most files one sample of it may be: 2 where a format reads it as a pair (issue
    328). The upload card says *both files if your reads are paired* only then."""


