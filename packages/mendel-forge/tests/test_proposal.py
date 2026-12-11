"""A proposal owns its life (forge plan, slice 1): only its methods move it, each checked against
one table, and each says what happened."""

from datetime import UTC, datetime

import pytest
from mendel_forge.pieces import KindName, PieceRef
from mendel_forge.proposals.draft import Actor, Command, ContractDraft, Move, Piece, Refused, Status
from mendel_forge.proposals.proposal import (
    MOVES,
    VERBS,
    Import,
    ModuleChange,
    Proposal,
    State,
    Update,
)

AT = datetime(2026, 12, 10, tzinfo=UTC)
AI, PERSON, REGISTRY = Actor.AI, Actor.PERSON, Actor.REGISTRY
FASTP = PieceRef(kind=KindName.TOOL, id="fastp")


def _opened(**kw) -> Proposal:
    proposal, events = Proposal.open("p1", "fastp", (FASTP,), Import(), by="ana", at=AT, **kw)
    assert [e.kind for e in events] == ["opened"]
    return proposal


def _drafted() -> Proposal:
    proposal = _opened()
    proposal, _ = proposal.change(FASTP, Command(move=Move.DRAFT, actor=AI,
                                                   item="contract:input:reads",
                                                   value={"name": "reads"}))
    proposal, _ = proposal.change(FASTP, Command(move=Move.DRAFT, actor=AI,
                                                   item="tests:test:small",
                                                   value={"name": "small"}))
    proposal, _ = proposal.drafted()
    return proposal


def _approve(proposal: Proposal, item: str, expected: int = 1) -> Proposal:
    proposal, _ = proposal.change(FASTP, Command(move=Move.APPROVE, actor=PERSON, item=item,
                                                   expected=expected, by="ana"))
    return proposal


def _ready() -> Proposal:
    proposal = _approve(_approve(_drafted(), "contract:input:reads"), "tests:test:small")
    proposal, _ = proposal.assembled("d1", [])
    proposal, _ = proposal.tested("d1", passed=True)
    return proposal


def test_a_proposal_opens_drafting_and_goes_to_review_when_drafted():
    proposal = _opened()
    assert proposal.state is State.DRAFTING and proposal.drafts == {"tool:fastp": ContractDraft()}
    assert _drafted().state is State.REVIEWING
    with pytest.raises(Refused, match="MF0535"):
        _drafted().drafted()


def test_a_change_clears_the_assembly_and_its_tests():
    proposal = _ready()
    assert proposal.assembly == "d1" and proposal.tests.passed
    proposal, _ = proposal.change(FASTP, Command(
        move=Move.CHANGE, actor=PERSON, item="contract:input:reads", expected=2,
        value={"name": "reads", "optional": True}, by="ana"))
    assert proposal.assembly is None and proposal.tests is None


def test_tests_of_an_older_assembly_are_ignored():
    proposal = _approve(_approve(_drafted(), "contract:input:reads"), "tests:test:small")
    proposal, _ = proposal.assembled("d1", [])
    proposal, _ = proposal.assembled("d2", [])
    proposal, events = proposal.tested("d1", passed=True)
    assert proposal.tests is None and events == []


def test_a_failed_assembly_is_recorded_not_a_state():
    proposal, events = _drafted().assembled(None, ["MF0511: the draft does not load"])
    assert proposal.state is State.REVIEWING
    assert proposal.assembly is None and "does not load" in proposal.failure
    assert [e.kind for e in events] == ["assembly_failed"]


def test_publishing_is_refused_until_every_item_is_decided_and_tests_passed():
    proposal, _ = _drafted().assembled("d1", [])
    assert proposal.ready() == ["tool:fastp: contract:input:reads waits for you",
                                "tool:fastp: tests:test:small waits for you",
                                "the tests have not passed for this assembly"]
    with pytest.raises(Refused, match="MF0536"):
        proposal.published(7, by="ana")
    proposal, events = _ready().published(7, by="ana")
    assert proposal.state is State.IN_REVIEW and proposal.pull_request == 7
    assert [e.kind for e in events] == ["published"]


def test_a_change_after_publishing_goes_back_to_review():
    proposal, _ = _ready().published(7, by="ana")
    proposal, _ = proposal.change(FASTP, Command(
        move=Move.CHANGE, actor=PERSON, item="tests:test:small", expected=2,
        value={"name": "smaller"}, by="ana"))
    assert proposal.state is State.REVIEWING and proposal.pull_request == 7


def test_accept_unchanged_is_the_persons_and_leaves_changed_items_waiting():
    proposal = _drafted()
    proposal, _ = proposal.accept_unchanged(
        {"tool:fastp": {"contract:input:reads": {"name": "reads"},
                        "tests:test:small": {"name": "x"}}},
        by="ana")
    reads = proposal.drafts["tool:fastp"].items["contract:input:reads"]
    assert reads.status is Status.APPROVED and reads.current.by == "ana"
    assert reads.current.actor is PERSON
    assert proposal.drafts["tool:fastp"].items["tests:test:small"].status is Status.PROPOSED


def test_rebase_reopens_only_what_the_new_change_touched():
    first = Update(changes=(ModuleChange(module="fastp", held="a" * 40, upstream="b" * 40),))
    proposal = _ready().model_copy(update={"reason": first})
    newer = Update(changes=(ModuleChange(module="fastp", held="a" * 40, upstream="c" * 40),))
    proposal, events = proposal.rebase(newer, {"tool:fastp": {Piece.TESTS}})
    items = proposal.drafts["tool:fastp"].items
    assert items["tests:test:small"].status is Status.REOPENED
    assert items["contract:input:reads"].status is Status.APPROVED
    assert proposal.reason == newer and proposal.assembly is None
    assert [e.kind for e in events] == ["rebased"]


def test_a_closed_or_merged_proposal_takes_no_change():
    closed, _ = _drafted().close("superseded by hand", by="ana")
    with pytest.raises(Refused, match="MF0535"):
        closed.change(FASTP, Command(move=Move.DRAFT, actor=AI, item="rules:rule:x",
                                       value={}))
    merged, _ = _ready().published(7, by="ana")[0].merged(by="ana")
    with pytest.raises(Refused, match="MF0535"):
        merged.close("too late", by="ana")


def test_a_module_the_proposal_does_not_hold_is_refused():
    with pytest.raises(Refused, match="MF0535"):
        _opened().change(PieceRef(kind=KindName.TOOL, id="star/align"),
                         Command(move=Move.DRAFT, actor=AI, item="contract:input:x", value={}))


def test_the_table_covers_every_method_and_state():
    assert {verb for _, verb in MOVES} == set(VERBS)
    assert {state for state, _ in MOVES} == {State.DRAFTING, State.REVIEWING, State.IN_REVIEW}
    assert all(MOVES.get((state, verb)) is None for state in (State.MERGED, State.CLOSED)
               for verb in VERBS)


def test_a_pull_request_closed_without_merging_goes_back_to_review():
    proposal, _ = _ready().published(7, by="ana")
    proposal, events = proposal.unpublished("closed on GitHub")
    assert (proposal.state, proposal.pull_request, proposal.failure) == (
        State.REVIEWING, None, "closed on GitHub")
    assert [e.kind for e in events] == ["unpublished"]


def test_only_an_update_is_rebased():
    newer = Update(changes=(ModuleChange(module="fastp", held="a" * 40, upstream="c" * 40),))
    with pytest.raises(Refused, match="MF0535"):
        _opened().rebase(newer, {"fastp": {Piece.TESTS}})


def test_a_persons_decision_ends_drafting():
    """Final review, issue 2: with no model, a lost job or an MCP client that never says it is
    done, a proposal stayed `drafting` and could never be published. A person's decision means
    a person is reviewing it."""
    proposal, _ = _opened().change(FASTP, Command(move=Move.DRAFT, actor=AI,
                                                    item="contract:input:reads", value={}))
    assert proposal.state is State.DRAFTING, "the AI's own proposals keep it drafting"
    proposal = _approve(proposal, "contract:input:reads")
    assert proposal.state is State.REVIEWING
    unchanged, _ = _opened().accept_unchanged({}, by="ana")
    assert unchanged.state is State.REVIEWING


def test_a_proposal_in_review_is_not_closed_behind_its_open_pull_request():
    """Final review, issue 4: closing it left the pull request open, which blocked every other
    publish and could still be merged on GitHub. Close or merge the pull request first."""
    proposal, _ = _ready().published(7, by="ana")
    with pytest.raises(Refused, match="MF0535"):
        proposal.close("no longer needed", by="ana")
