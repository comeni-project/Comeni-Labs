"""A proposal's contract draft (forge plan, slice 1): the AI or the registry proposes, a person
decides, nothing is overwritten, and there is no order to the pieces."""

import pytest
from mendel_forge.proposals.draft import (
    Actor,
    Command,
    ContractDraft,
    Move,
    Piece,
    Refused,
    Status,
)

AI, PERSON, REGISTRY = Actor.AI, Actor.PERSON, Actor.REGISTRY


def _do(draft: ContractDraft, move, actor, item, **kw) -> ContractDraft:
    return draft.apply(Command(move=move, actor=actor, item=item, **kw))


def _decided_port() -> ContractDraft:
    draft = _do(ContractDraft(), Move.DRAFT, AI, "contract:input:reads", value={"name": "reads"})
    draft = _do(draft, Move.APPROVE, PERSON, "contract:input:reads", expected=1, by="ana")
    draft = _do(draft, Move.DRAFT, AI, "parameters:param:threads", value={"type": "int"})
    draft = _do(draft, Move.APPROVE, PERSON, "parameters:param:threads", expected=1, by="ana")
    draft = _do(draft, Move.DRAFT, AI, "tests:test:small", value={"name": "small"})
    return _do(draft, Move.APPROVE, PERSON, "tests:test:small", expected=1, by="ana")


def test_an_ai_proposal_may_create_any_piece_in_any_order():
    draft = _do(ContractDraft(), Move.DRAFT, AI, "measurers:measurer:x", value={"id": "x"})
    assert draft.items["measurers:measurer:x"].status is Status.PROPOSED
    assert draft.items["measurers:measurer:x"].piece == Piece.MEASURERS


def test_the_ai_cannot_decide():
    draft = _do(ContractDraft(), Move.DRAFT, AI, "contract:input:reads", value={})
    with pytest.raises(Refused, match="MF0505"):
        _do(draft, Move.APPROVE, AI, "contract:input:reads", expected=1)


def test_the_registry_proposes_like_the_ai():
    draft = _do(ContractDraft(), Move.DRAFT, REGISTRY, "contract:input:reads", value={})
    assert draft.items["contract:input:reads"].status is Status.PROPOSED
    with pytest.raises(Refused, match="MF0505"):
        _do(draft, Move.APPROVE, REGISTRY, "contract:input:reads", expected=1)


def test_a_persons_write_counts_at_once():
    draft = _do(ContractDraft(), Move.WRITE, PERSON, "contract:process", value={}, by="ana")
    assert draft.items["contract:process"].status is Status.APPROVED


def test_rejecting_a_revision_of_a_decided_item_keeps_the_decided_value():
    draft = _decided_port()
    draft = _do(draft, Move.REVISE, AI, "contract:input:reads", value={"name": "reads", "x": 1})
    draft = _do(draft, Move.REJECT, PERSON, "contract:input:reads", expected=3, by="ana")
    item = draft.items["contract:input:reads"]
    assert item.status is Status.APPROVED and item.value == {"name": "reads"}


def test_a_stale_command_is_refused():
    draft = _decided_port()
    with pytest.raises(Refused, match="changed since you looked"):
        _do(draft, Move.CHANGE, PERSON, "contract:input:reads", expected=1, value={}, by="ana")


@pytest.mark.parametrize("key", ["questions:role", "contract:input:../x", "Contract:input:a",
                                 "tests:none"])
def test_a_key_outside_the_grammar_is_refused(key):
    with pytest.raises(Refused, match="MF0506"):
        _do(ContractDraft(), Move.DRAFT, AI, key, value={})


def test_changing_a_decided_port_reopens_decided_parameters_and_tests():
    draft = _do(_decided_port(), Move.CHANGE, PERSON, "contract:input:reads", expected=2,
                value={"name": "reads", "optional": True}, by="ana")
    assert draft.items["parameters:param:threads"].status is Status.REOPENED
    assert draft.items["parameters:param:threads"].value == {"type": "int"}
    assert draft.items["tests:test:small"].status is Status.REOPENED
    assert draft.items["contract:input:reads"].status is Status.APPROVED


def test_values_skip_removed_items_and_unresolved_lists_what_waits():
    draft = _decided_port()
    draft = _do(draft, Move.DRAFT, AI, "contract:output:bam", value={"name": "bam"})
    draft = _do(draft, Move.REMOVE, PERSON, "tests:test:small", expected=2, by="ana")
    assert set(draft.values()) == {"contract:input:reads", "parameters:param:threads",
                                   "contract:output:bam"}
    assert draft.unresolved() == ["contract:output:bam"]


def test_a_draft_takes_its_key_grammar_from_its_kind():
    """A tool draft names tool items; another kind's key is refused, not guessed."""
    with pytest.raises(Refused, match="MF0506"):
        ContractDraft().apply(Command(move=Move.DRAFT, actor=Actor.AI, item="format:id",
                                      value="bed"))
    with pytest.raises(Refused, match="MF0538"):
        ContractDraft(kind="tool_measurer").apply(Command(move=Move.DRAFT, actor=Actor.AI,
                                                   item="format:id", value="bed"))
