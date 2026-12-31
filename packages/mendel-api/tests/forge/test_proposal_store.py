"""Proposals in Postgres (forge plan, slice 2a): what the domain says, kept; only what changed is
written, and a race between two decisions on one revision loses cleanly."""

from datetime import UTC, datetime

import pytest
import sqlalchemy as sa
from mendel_api.db import session_scope
from mendel_api.services.forge import store
from mendel_api_tests.database import reachable
from mendel_forge.pieces import KindName, PieceRef
from mendel_forge.proposals.draft import Actor, Command, Move, Refused
from mendel_forge.proposals.proposal import Import, Proposal, State

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

AT = datetime(2026, 12, 10, tzinfo=UTC)


def _t(path: str) -> PieceRef:
    return PieceRef(kind=KindName.TOOL, id=path)


@pytest.fixture(autouse=True)
def empty():
    with session_scope() as db:
        for table in ("forge_pull_request", "forge_test_run", "forge_proposal_dependency",
                      "forge_proposal_event", "forge_proposal_revision", "forge_proposal_item",
                      "forge_proposal_sample", "forge_proposal_piece", "forge_proposal"):
            db.execute(sa.text(f"DELETE FROM {table}"))


def _draft(item: str, value) -> Command:
    return Command(move=Move.DRAFT, actor=Actor.AI, item=item, value=value, because="read it")


def _opened() -> Proposal:
    proposal, events = Proposal.open("p1", "samtools", (_t("samtools/sort"), _t("samtools/index")),
                                     Import(), by="ana", at=AT)
    store.save(None, proposal, events)
    return proposal


def test_a_proposal_comes_back_as_it_was_saved():
    before = _opened()
    after, _ = before.change(_t("samtools/sort"), _draft("contract:input:bam", {"name": "bam"}))
    after, events = after.drafted()
    store.save(before, after, events)
    loaded = store.load("p1")
    assert loaded == after
    bam = loaded.drafts["tool:samtools/sort"].items["contract:input:bam"]
    assert bam.current.because == "read it"
    assert [e.kind for e in store.events("p1")] == ["opened", "drafted"]


def test_two_decisions_on_one_revision_cannot_both_land():
    before = _opened()
    after, _ = before.change(_t("samtools/sort"), _draft("contract:input:bam", {"name": "bam"}))
    store.save(before, after, [])
    with pytest.raises(Refused, match="MF0506"):
        store.save(before, after, [])


def test_update_applies_one_method_under_the_lock():
    _opened()
    after = store.update("p1", lambda p: p.change(_t("samtools/index"),
                                                  _draft("tests:test:small", {"name": "s"})))
    assert store.load("p1") == after
    assert after.drafts["tool:samtools/index"].unresolved() == ["tests:test:small"]


def test_an_unknown_proposal_is_a_key_error():
    with pytest.raises(KeyError):
        store.load("nope")


def test_summaries_say_what_waits():
    _opened()
    store.update("p1", lambda p: p.change(_t("samtools/sort"), _draft("contract:input:bam", {})))
    store.update("p1", lambda p: p.change(_t("samtools/index"), _draft("contract:input:bai", {})))
    [summary] = store.summaries()
    assert (summary.id, summary.subject, summary.state, summary.waiting) == (
        "p1", "samtools", State.DRAFTING, 2)
    assert summary.pieces == ["tool:samtools/sort", "tool:samtools/index"]
    [open_] = store.open_proposals()
    assert (open_.id, open_.tool, open_.changes) == ("p1", "samtools", ())


def _opened_on(proposal_id: str, *depends_on: str) -> Proposal:
    proposal, events = Proposal.open(proposal_id, "samtools", (_t("samtools/sort"),), Import(),
                                     by="ana", at=AT, depends_on=depends_on)
    store.save(None, proposal, events)
    return proposal


def test_dependencies_are_rows_held_to_the_proposals_they_name():
    """Keys and one source, decision 3: a JSON list of ids named proposals nothing held."""
    _opened_on("p0")
    _opened_on("p00")
    _opened_on("p1", "p00", "p0")
    assert store.load("p1").depends_on == ("p00", "p0"), "in the order they were given"
    with session_scope() as db:
        rows = db.execute(sa.text("SELECT depends_on FROM forge_proposal_dependency "
                                  "WHERE proposal = 'p1' ORDER BY position")).scalars().all()
    assert rows == ["p00", "p0"]


def test_a_dependency_on_no_proposal_is_refused():
    with pytest.raises(Refused, match="MF0544"):
        _opened_on("p1", "nothing")


def test_the_pull_request_is_read_from_its_own_row():
    """Keys and one source, decision 3: the proposal kept the number beside the row holding it."""
    _opened()
    with session_scope() as db:
        for number, state in ((41, "closed"), (42, "open")):
            db.execute(sa.text(
                "INSERT INTO forge_pull_request (proposal, number, url, branch, state, checks, "
                "head, digest, opened_by, opened_at) VALUES ('p1', :n, 'u', 'b', :s, 'pending', "
                "'', '', 'ana', now())"), {"n": number, "s": state})
    assert store.load("p1").pull_request == 42
