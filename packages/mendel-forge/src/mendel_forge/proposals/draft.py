"""One module's draft contract inside a proposal: items, and every revision of each.

**Append-only.** An item's history is its list of revisions, decisions included; nothing is
overwritten, so what the AI or the registry proposed stays visible beside what a person decided.

**No order.** Forging went piece by piece; a proposal's agent drafts everything at once and the
person reviews in any order. What the order used to protect is kept by the dependency graph:
changing a decided item re-opens the decided items that depend on it, and `assemble` checks the
whole. There is no `questions` piece: questions are asked in the chat.
"""

import re
from enum import StrEnum

from comeni_core.diagnostics import coded
from pydantic import BaseModel, ConfigDict, JsonValue


class Refused(ValueError):
    """A move the draft or the proposal does not allow; its message carries the code."""


class Piece(StrEnum):
    CONTRACT = "contract"
    PARAMETERS = "parameters"
    VOCABULARY = "vocabulary"
    RULES = "rules"
    TESTS = "tests"
    MEASURERS = "measurers"


class Actor(StrEnum):
    AI = "ai"
    PERSON = "person"
    REGISTRY = "registry"
    """The registry's current value, an update's starting point: a proposal like the AI's."""


class Move(StrEnum):
    # Proposals (the AI's or the registry's): they wait for a person.
    DRAFT = "draft"
    REVISE = "revise"
    ADD = "add"
    PROPOSE_REMOVAL = "propose_removal"
    # Decisions: only a person issues them, and they count at once.
    WRITE = "write"
    APPROVE = "approve"
    CHANGE = "change"
    REJECT = "reject"
    REMOVE = "remove"


PROPOSALS = frozenset({Move.DRAFT, Move.REVISE, Move.ADD, Move.PROPOSE_REMOVAL})
DECISIONS = frozenset(Move) - PROPOSALS
VALUE_MOVES = frozenset({Move.DRAFT, Move.REVISE, Move.ADD, Move.WRITE, Move.CHANGE})
_DECIDING = frozenset({Move.WRITE, Move.CHANGE})


class Status(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    REMOVED = "removed"
    REOPENED = "reopened"
    """Was decided; something it depends on changed. Keeps its value, needs deciding again."""


SETTLED = frozenset({Status.APPROVED, Status.REMOVED})
_OPEN_TO_DECIDE = frozenset({Status.PROPOSED, Status.REOPENED})

DEPENDS: dict[Piece, frozenset[Piece]] = {
    Piece.CONTRACT: frozenset({Piece.PARAMETERS, Piece.VOCABULARY, Piece.RULES, Piece.TESTS,
                               Piece.MEASURERS}),
    Piece.PARAMETERS: frozenset({Piece.RULES, Piece.TESTS}),
    Piece.VOCABULARY: frozenset({Piece.RULES, Piece.MEASURERS}),
    Piece.RULES: frozenset({Piece.TESTS}),
    Piece.TESTS: frozenset({Piece.MEASURERS}),
    Piece.MEASURERS: frozenset(),
}
"""Declared, not inferred: which pieces a decided change re-opens (transitively)."""

KEY = re.compile(
    r"^(contract|parameters|vocabulary|rules|tests|measurers):"
    r"[a-z_]+(:[A-Za-z][A-Za-z0-9._-]{0,120})?$"
)
"""Every item key: `<piece>:<kind>[:<name>]`. A key names a file in the draft layer, so nothing
outside this grammar (a `/`, a `..`, a space) is ever accepted."""


def piece_of(key: str) -> str:
    return key.split(":", 1)[0]


def _grammar(kind: str):
    """The key grammar of `kind` (imported here: `pieces` builds on this module)."""
    from mendel_forge.pieces.kinds import kind_of
    return kind_of(kind).grammar


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Revision(_Frozen):
    n: int
    move: Move
    actor: Actor
    value: JsonValue = None
    because: str | None = None
    invocation: str | None = None
    """The model call that produced it, if any (`ai_invocation.id`)."""
    by: str | None = None


class Item(_Frozen):
    key: str
    piece: str
    revisions: tuple[Revision, ...]
    status: Status

    @property
    def current(self) -> Revision:
        return self.revisions[-1]

    @property
    def value(self) -> JsonValue:
        return next((r.value for r in reversed(self.revisions)
                     if r.move in VALUE_MOVES or (r.move is Move.REJECT and r.value is not None)),
                    None)

    @property
    def decided(self) -> JsonValue:
        """The value as last decided: what a rejected proposal falls back to."""
        decided, pending = None, None
        for r in self.revisions:
            if r.move in PROPOSALS:
                pending = r.value
            elif r.move is Move.APPROVE:
                decided = pending
            elif r.move in _DECIDING or (r.move is Move.REJECT and r.value is not None):
                decided = r.value
        return decided

    @property
    def was_decided(self) -> bool:
        return any(r.move in {Move.APPROVE, Move.WRITE, Move.CHANGE} for r in self.revisions)


class Command(_Frozen):
    move: Move
    actor: Actor
    item: str
    expected: int | None = None
    """The revision number this was issued against; a stale one is refused."""
    value: JsonValue = None
    because: str | None = None
    invocation: str | None = None
    by: str | None = None


class ContractDraft(_Frozen):
    kind: str = "tool"
    """The kind of piece it drafts, whose grammar names its items and what re-opens what."""
    items: dict[str, Item] = {}

    def apply(self, command: Command) -> "ContractDraft":
        """The draft after `command`, or `Refused`. Never changes `self`."""
        move, actor = command.move, command.actor
        if not _grammar(self.kind).key.match(command.item):
            raise Refused(coded("MF0506", f"{command.item!r} is not an item key: "
                                "<piece>:<kind>[:<name>]; a kind is lowercase letters and '_' "
                                "only, a name may also hold digits, '.' and '-'"))
        if command.item == "tests:none":
            raise Refused(coded("MF0506", "a tool needs at least one test: nothing publishes "
                                          "untested"))
        if move in DECISIONS and actor is not Actor.PERSON:
            raise Refused(coded("MF0505", f"{actor} may not {move}: only a person decides"))
        if move in PROPOSALS and actor is Actor.PERSON:
            raise Refused(coded("MF0506", f"a person does not {move}; write or change it"))
        item = self.items.get(command.item)
        if item is not None and actor is Actor.PERSON and command.expected is None:
            raise Refused(coded("MF0506", f"{command.item} exists: say which revision you "
                                          "decided on"))
        if item is not None and command.expected is not None \
                and command.expected != item.current.n:
            raise Refused(coded("MF0506", f"{command.item} is at revision {item.current.n}, not "
                                          f"{command.expected}: it changed since you looked"))
        status = _next_status(item, command)
        value = command.value
        if move is Move.REJECT and item is not None and item.was_decided:
            # "No, keep it": refusing a change to something decided restores what was decided.
            status, value = Status.APPROVED, item.decided
        piece = piece_of(command.item)
        revision = Revision(n=item.current.n + 1 if item else 1, move=move, actor=actor,
                            value=value, because=command.because,
                            invocation=command.invocation, by=command.by)
        updated = Item(key=command.item, piece=piece,
                       revisions=(*(item.revisions if item else ()), revision), status=status)
        draft = self.model_copy(update={"items": {**self.items, command.item: updated}})
        if item is not None and item.was_decided and _changes_what_counts(item, command, status):
            draft = draft.reopen(piece)
        return draft

    def values(self) -> dict[str, JsonValue]:
        """Every item's value, removed ones left out: what validation and assembly read."""
        return {key: item.value for key, item in sorted(self.items.items())
                if item.status is not Status.REMOVED}

    def unresolved(self) -> list[str]:
        """What still waits for a person."""
        return sorted(key for key, item in self.items.items() if item.status not in SETTLED)

    def reopen(self, piece: str, *, itself: bool = False) -> "ContractDraft":
        """Decided items of every piece downstream of `piece` (and `piece`'s own, with
        `itself`) go re-opened; values kept."""
        depends = _grammar(self.kind).depends
        downstream: set[str] = {piece} if itself else set()
        frontier = set(depends.get(piece, ()))
        while frontier:
            nxt = frontier.pop()
            if nxt not in downstream:
                downstream.add(nxt)
                frontier |= depends.get(nxt, frozenset())
        items = {key: item.model_copy(update={"status": Status.REOPENED})
                 if item.piece in downstream and item.status is Status.APPROVED else item
                 for key, item in self.items.items()}
        return self.model_copy(update={"items": items})


def _next_status(item: Item | None, command: Command) -> Status:
    move = command.move
    if item is None:
        if move in {Move.DRAFT, Move.ADD}:
            return Status.PROPOSED
        if move is Move.WRITE:
            return Status.APPROVED
        raise Refused(coded("MF0506", f"{command.item} does not exist yet, so it cannot {move}"))
    if item.status is Status.REMOVED and move is not Move.WRITE:
        raise Refused(coded("MF0506", f"{command.item} was removed; write it again to restore "
                                      "it"))
    if move in {Move.REVISE, Move.PROPOSE_REMOVAL}:
        return Status.PROPOSED
    if move in {Move.DRAFT, Move.ADD}:
        raise Refused(coded("MF0506", f"{command.item} exists already: revise it instead"))
    if move in {Move.WRITE, Move.CHANGE}:
        return Status.APPROVED
    if move is Move.REMOVE:
        return Status.REMOVED
    if move not in {Move.APPROVE, Move.REJECT} or item.status not in _OPEN_TO_DECIDE:
        raise Refused(coded("MF0506", f"{command.item} is {item.status}: nothing to {move}"))
    if move is Move.REJECT:
        return Status.REJECTED
    proposing = next(r for r in reversed(item.revisions)
                     if r.move in PROPOSALS or r.move in _DECIDING)
    return Status.REMOVED if proposing.move is Move.PROPOSE_REMOVAL else Status.APPROVED


def _changes_what_counts(item: Item, command: Command, status: Status) -> bool:
    """A decision that replaces or removes a value that counted."""
    if command.move in {Move.CHANGE, Move.REMOVE, Move.WRITE}:
        return True
    reapproved = item.status is Status.REOPENED
    return command.move is Move.APPROVE and status in SETTLED and not reapproved
