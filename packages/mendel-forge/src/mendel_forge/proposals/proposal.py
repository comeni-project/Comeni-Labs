"""A proposal: one change to the registry, grouped by tool, and everything that happens to it.

**Only its own methods move it**, each checked first against `MOVES` (state × verb → state), and
each returns the proposal after it with the events it caused. The draft contracts (one per piece)
keep each item's history; the events keep only the proposal's life, so nothing is recorded twice.

- **Values, then decisions.** Assembling and testing need every item to have a value, and run on
  the AI's proposals, so an update arrives drafted *and* tested. Publishing needs every item
  decided by a person and passing tests for the current assembly.
- **Any change makes the assembly and its tests stale**, and a change after publishing sends the
  proposal back to review; the next publish pushes to the same pull request.
- **Failure is not a state.** A failed assembly or test run is recorded in `failure` with its
  reason; the person retries or asks in the chat.
- **A newer upstream change moves the same proposal forward** (`rebase`): the items it touches
  re-open, every other decision stands.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from comeni_core.diagnostics import coded
from pydantic import BaseModel, ConfigDict, Field, JsonValue

from mendel_forge.pieces.kinds import PieceRef
from mendel_forge.proposals.draft import (
    Actor,
    Command,
    ContractDraft,
    Move,
    Refused,
    Status,
)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ModuleChange(_Frozen):
    module: str
    held: str
    """The commit the registry holds the module at."""
    upstream: str
    """The commit upstream has it at now."""


class Import(_Frozen):
    kind: Literal["import"] = "import"


class Recreate(_Frozen):
    """From scratch, ignoring the registry's current contract."""

    kind: Literal["recreate"] = "recreate"


class Update(_Frozen):
    kind: Literal["update"] = "update"
    changes: tuple[ModuleChange, ...]


Reason = Annotated[Import | Recreate | Update, Field(discriminator="kind")]


class State(StrEnum):
    DRAFTING = "drafting"
    """The agent is working: proposing, assembling, testing."""
    REVIEWING = "reviewing"
    """Waiting on a person."""
    IN_REVIEW = "in_review"
    """Its pull request is open."""
    MERGED = "merged"
    CLOSED = "closed"


OPEN = frozenset({State.DRAFTING, State.REVIEWING, State.IN_REVIEW})

VERBS = ("change", "decide", "drafted", "accept_unchanged", "assembled", "tested", "published",
         "unpublished", "merged", "close", "rebase")

MOVES: dict[tuple[State, str], State] = {
    (State.DRAFTING, "change"): State.DRAFTING,
    (State.DRAFTING, "decide"): State.REVIEWING,
    (State.REVIEWING, "change"): State.REVIEWING,
    (State.REVIEWING, "decide"): State.REVIEWING,
    (State.IN_REVIEW, "decide"): State.REVIEWING,
    (State.IN_REVIEW, "change"): State.REVIEWING,
    **{(s, "accept_unchanged"): State.REVIEWING for s in (State.DRAFTING, State.REVIEWING)},
    (State.IN_REVIEW, "accept_unchanged"): State.REVIEWING,
    (State.DRAFTING, "drafted"): State.REVIEWING,
    **{(s, "assembled"): s for s in (State.DRAFTING, State.REVIEWING)},
    **{(s, "tested"): s for s in (State.DRAFTING, State.REVIEWING)},
    (State.REVIEWING, "published"): State.IN_REVIEW,
    (State.IN_REVIEW, "unpublished"): State.REVIEWING,
    (State.IN_REVIEW, "merged"): State.MERGED,
    # Not from `in_review` (final review): its pull request is open; close or merge it first.
    **{(s, "close"): State.CLOSED for s in (State.DRAFTING, State.REVIEWING)},
    **{(s, "rebase"): s for s in (State.DRAFTING, State.REVIEWING)},
    (State.IN_REVIEW, "rebase"): State.REVIEWING,
}
"""Every legal move. A verb missing for a state is refused (`MF0535`)."""


class EventKind(StrEnum):
    OPENED = "opened"
    DRAFTED = "drafted"
    ASSEMBLED = "assembled"
    ASSEMBLY_FAILED = "assembly_failed"
    TESTED = "tested"
    PUBLISHED = "published"
    UNPUBLISHED = "unpublished"
    MERGED = "merged"
    REBASED = "rebased"
    CLOSED = "closed"


class ProposalEvent(_Frozen):
    """Something that happened to the proposal itself; what happened to an item is its revision."""

    kind: EventKind
    data: dict[str, JsonValue] = {}
    by: str | None = None


class TestOutcome(_Frozen):
    __test__ = False  # not a pytest class

    digest: str
    passed: bool
    says: str | None = None


class Proposal(_Frozen):
    id: str
    subject: str
    """What it is about: the tool for a tool proposal, the piece's id otherwise."""
    pieces: tuple[PieceRef, ...]
    reason: Reason
    state: State
    drafts: dict[str, ContractDraft]
    assembly: str | None = None
    """The digest of the draft layer last assembled from the current values."""
    tests: TestOutcome | None = None
    """The latest test result for `assembly`."""
    failure: str | None = None
    pull_request: int | None = None
    depends_on: tuple[str, ...] = ()
    """Other open proposals whose drafts this one's assembly reads."""
    opened_by: str
    opened_at: datetime

    @classmethod
    def open(cls, id: str, subject: str, pieces: tuple[PieceRef, ...], reason: Reason, *, by: str,
             at: datetime, drafts: dict[str, ContractDraft] | None = None,
             depends_on: tuple[str, ...] = ()) -> tuple["Proposal", list[ProposalEvent]]:
        if not pieces:
            raise Refused(coded("MF0535", "a proposal holds at least one piece"))
        proposal = cls(id=id, subject=subject, pieces=tuple(pieces), reason=reason,
                       state=State.DRAFTING,
                       drafts={str(p): (drafts or {}).get(str(p), ContractDraft(kind=p.kind.value))
                               for p in pieces},
                       depends_on=tuple(depends_on), opened_by=by, opened_at=at)
        return proposal, [ProposalEvent(kind=EventKind.OPENED, by=by,
                                        data={"reason": reason.kind,
                                              "pieces": [str(p) for p in pieces]})]

    def _to(self, verb: str) -> State:
        after = MOVES.get((self.state, verb))
        if after is None:
            raise Refused(coded("MF0535", f"a proposal that is {self.state} cannot be {verb}"))
        return after

    def _stale(self, **update) -> "Proposal":
        """The proposal after a change to its values: the assembly and its tests no longer hold."""
        return self.model_copy(update={"assembly": None, "tests": None, "failure": None,
                                       **update})

    def change(self, piece: PieceRef | str,
               command: Command) -> tuple["Proposal", list[ProposalEvent]]:
        """An item proposed (the AI's, the registry's) or decided (a person's), in one piece. **A
        person's decision ends drafting** (final review): whoever decides is reviewing it, so a
        proposal whose drafting turn never finished is not stuck."""
        state = self._to("decide" if command.actor is Actor.PERSON else "change")
        key = str(piece)
        if key not in self.drafts:
            raise Refused(coded("MF0535", f"this proposal does not hold {key!r}"))
        draft = self.drafts[key].apply(command)
        return self._stale(state=state, drafts={**self.drafts, key: draft}), []

    def drafted(self) -> tuple["Proposal", list[ProposalEvent]]:
        """The agent's drafting turn is over: the proposal waits on a person."""
        return (self.model_copy(update={"state": self._to("drafted")}),
                [ProposalEvent(kind=EventKind.DRAFTED)])

    def accept_unchanged(self, registry: dict[str, dict[str, JsonValue]], *,
                         by: str) -> tuple["Proposal", list[ProposalEvent]]:
        """**One click, the person's**: every proposed item whose value is the registry's own is
        approved by `by`. Anything that differs keeps waiting."""
        state = self._to("accept_unchanged")
        drafts = dict(self.drafts)
        for piece, draft in sorted(self.drafts.items()):
            held = registry.get(piece, {})
            for key, item in sorted(draft.items.items()):
                if item.status is Status.PROPOSED and key in held and item.value == held[key]:
                    draft = draft.apply(Command(move=Move.APPROVE, actor=Actor.PERSON, item=key,
                                                expected=item.current.n, by=by))
            drafts[piece] = draft
        if drafts == self.drafts:
            return self.model_copy(update={"state": state}), []
        return self._stale(state=state, drafts=drafts), []

    def assembled(self, digest: str | None,
                  problems: list[str]) -> tuple["Proposal", list[ProposalEvent]]:
        """The draft layer was checked and written (`digest`), or refused (`problems`)."""
        state = self._to("assembled")
        if problems or digest is None:
            said = "; ".join(problems) or "the draft layer could not be written"
            return (self.model_copy(update={"state": state, "assembly": None, "tests": None,
                                            "failure": said}),
                    [ProposalEvent(kind=EventKind.ASSEMBLY_FAILED, data={"problems": problems})])
        return (self.model_copy(update={"state": state, "assembly": digest, "tests": None,
                                        "failure": None}),
                [ProposalEvent(kind=EventKind.ASSEMBLED, data={"digest": digest})])

    def tested(self, digest: str, *, passed: bool,
               says: str | None = None) -> tuple["Proposal", list[ProposalEvent]]:
        """A test result, kept only for the current assembly: an older one is about values that
        have since changed."""
        state = self._to("tested")
        if digest != self.assembly:
            return self, []
        outcome = TestOutcome(digest=digest, passed=passed, says=says)
        failure = None if passed else f"the tests failed: {says or 'see the test runs'}"
        return (self.model_copy(update={"state": state, "tests": outcome, "failure": failure}),
                [ProposalEvent(kind=EventKind.TESTED, data={"digest": digest, "passed": passed})])

    def ready(self) -> list[str]:
        """What stops publishing; empty when nothing does."""
        stops = [f"{piece}: {key} waits for you"
                 for piece in map(str, self.pieces) for key in self.drafts[piece].unresolved()]
        if self.assembly is None:
            stops.append("it is not assembled")
        if self.tests is None or not self.tests.passed or self.tests.digest != self.assembly:
            stops.append("the tests have not passed for this assembly")
        return stops

    def published(self, number: int, *, by: str) -> tuple["Proposal", list[ProposalEvent]]:
        state = self._to("published")
        stops = self.ready()
        if stops:
            raise Refused(coded("MF0536", "it cannot be published yet: " + "; ".join(stops)))
        return (self.model_copy(update={"state": state, "pull_request": number}),
                [ProposalEvent(kind=EventKind.PUBLISHED, by=by, data={"number": number,
                                                                     "digest": self.assembly})])

    def unpublished(self, why: str) -> tuple["Proposal", list[ProposalEvent]]:
        """Its pull request was closed without merging: back to review, the reason recorded."""
        return (self.model_copy(update={"state": self._to("unpublished"), "pull_request": None,
                                        "failure": why}),
                [ProposalEvent(kind=EventKind.UNPUBLISHED, data={"why": why})])

    def merged(self, *, by: str) -> tuple["Proposal", list[ProposalEvent]]:
        return (self.model_copy(update={"state": self._to("merged")}),
                [ProposalEvent(kind=EventKind.MERGED, by=by)])

    def close(self, why: str, *, by: str) -> tuple["Proposal", list[ProposalEvent]]:
        return (self.model_copy(update={"state": self._to("close")}),
                [ProposalEvent(kind=EventKind.CLOSED, by=by, data={"why": why})])

    def rebase(self, change: Update,
               touched: dict[str, set[str]]) -> tuple["Proposal", list[ProposalEvent]]:
        """Upstream moved again: the reason follows it, and the decided items of each touched
        piece (and what depends on them) re-open."""
        state = self._to("rebase")
        if not isinstance(self.reason, Update):
            raise Refused(coded("MF0535", f"only an update moves to a newer upstream change; "
                                          f"this is a {self.reason.kind}"))
        drafts = dict(self.drafts)
        for key, parts in sorted(touched.items()):
            if key not in drafts:
                raise Refused(coded("MF0535", f"this proposal does not hold {key!r}"))
            for part in sorted(parts):
                drafts[key] = drafts[key].reopen(part, itself=True)
        return (self._stale(state=state, drafts=drafts, reason=change),
                [ProposalEvent(kind=EventKind.REBASED, data={
                    "changes": [c.model_dump(mode="json") for c in change.changes]})])
