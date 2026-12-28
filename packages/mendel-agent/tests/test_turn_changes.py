"""What a turn changed, and taking it back (step 2, slice 3)."""

import json

import pytest
from comeni_ai.agent import AgentReply, ScriptedAgentTransport, ToolCall
from fastapi.testclient import TestClient
from mendel_agent import conversation, loop
from mendel_agent.main import create_app
from mendel_api.db import session_scope
from mendel_api.models import PipelineDraft
from mendel_api.services import agent_record as record
from mendel_api.services import changes, decisions, drafts
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable
from mendel_authoring.payloads import DecisionChange
from mendel_resolver.goal import Goal
from support.example import example_mapping

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

AGENT = "builder-agent"
HISAT2 = "nf-core/hisat2/align@2.2.2"


def _draft() -> str:
    draft = drafts.create("changes", "ana")
    decisions.import_goal(draft, Goal.model_validate(example_mapping()), who="ana")
    return draft


def _seq(draft: str) -> int:
    with session_scope() as db:
        return db.get(PipelineDraft, draft).decision_sequence


def _value(draft: str, name: str):
    found = [p for p in decisions.read(draft).parameters if p.name == name]
    return (found[0].value, found[0].by) if found else (None, None)


def _set(draft: str, name: str, value, who: str, actor: str = "person") -> None:
    changes.apply(draft, DecisionChange(kind="parameter", subject=name, value=value, actor=actor,
                                        because="test" if actor == "model" else None), who=who)


def test_the_changes_since_a_sequence_are_the_agents_with_before_and_after(clean):
    draft = _draft()
    _set(draft, "min_mqs", 10, "ana")
    start = _seq(draft)
    _set(draft, "min_mqs", 20, AGENT, "model")
    _set(draft, "sa_index_nbases", 3, AGENT, "model")
    _set(draft, "memory", "8 GB", "ana")  # the person's own, during the turn: not the turn's
    found = decisions.changes_since(draft, start, who=AGENT)
    assert [(c["family"], c["key"], c["before"], c["after"]) for c in found] == [
        ("parameter", "min_mqs", {"name": "min_mqs", "value": 10},
         {"name": "min_mqs", "value": 20}),
        ("parameter", "sa_index_nbases", None, {"name": "sa_index_nbases", "value": 3}),
    ]
    assert all(c["revision"] for c in found)


def test_revoking_a_change_restores_what_was_there_as_the_persons(clean):
    draft = _draft()
    _set(draft, "min_mqs", 10, "ana")
    start = _seq(draft)
    _set(draft, "min_mqs", 20, AGENT, "model")
    [change] = decisions.changes_since(draft, start, who=AGENT)
    changes.restore(draft, [change["revision"]], start, who="ana")
    assert _value(draft, "min_mqs") == (10, "person")


def test_revoking_a_change_to_something_new_withdraws_it(clean):
    draft = _draft()
    start = _seq(draft)
    _set(draft, "sa_index_nbases", 3, AGENT, "model")
    [change] = decisions.changes_since(draft, start, who=AGENT)
    changes.restore(draft, [change["revision"]], start, who="ana")
    assert _value(draft, "sa_index_nbases")[0] is None


def test_a_change_made_again_since_is_not_revoked_and_nothing_moves(clean):
    draft = _draft()
    start = _seq(draft)
    _set(draft, "min_mqs", 20, AGENT, "model")
    _set(draft, "sa_index_nbases", 3, AGENT, "model")
    turn = decisions.changes_since(draft, start, who=AGENT)
    _set(draft, "sa_index_nbases", 5, "ana")
    with pytest.raises(LookupError, match="MI0233"):
        changes.restore(draft, [c["revision"] for c in turn], start, who="ana")
    assert _value(draft, "min_mqs")[0] == 20, "all or nothing: the first change stands too"


def test_a_turn_that_changed_the_pipeline_ends_with_what_it_changed(clean, monkeypatch):
    draft = _draft()
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(draft, who="ana")
    first = loop.add_person_turn(session_id, "build it")
    loop.run_turn(session_id, first, transport=ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="b0", name="resolve", arguments={})]),
        AgentReply(text="Built.")]))
    seq = loop.add_person_turn(session_id, "use HISAT2, the machines are small")
    script = ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="r", name="read_goal", arguments={})]),
        AgentReply(calls=[ToolCall(id="c", name="choose_tool", arguments={
            "type_id": "alignment.bam", "contract": HISAT2, "because": "little memory"})]),
        AgentReply(calls=[ToolCall(id="b", name="resolve", arguments={})]),
        AgentReply(text="Switched to HISAT2."),
    ])
    loop.run_turn(session_id, seq, transport=script)
    cards = [e for e in record.events(loop.conversation_of(session_id)) if e["kind"] == "card"
             and e["card"] == "files_changed"]
    changed = cards[-1]
    assert changed["turn"] == seq
    body = changed["body"]
    assert [(c["family"], c["after"]["contract"]) for c in body["changes"]] == [
        ("producer", HISAT2)]
    assert body["changes"][0]["because"] == "little memory"
    assert body["before"] and body["after"] and body["after"] != body["before"]
    assert "hisat2" in body["after"].lower() and body["added"] >= 1 and body["removed"] >= 1


def test_a_turn_that_changed_nothing_says_nothing_about_it(clean, monkeypatch):
    draft = _draft()
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(draft, who="ana")
    seq = loop.add_person_turn(session_id, "what is this?")
    loop.run_turn(session_id, seq,
                  transport=ScriptedAgentTransport([AgentReply(text="A pipeline.")]))
    assert not [e for e in record.events(loop.conversation_of(session_id)) if e["kind"] == "card"]


def test_the_revoke_route_takes_back_a_turns_changes_and_rebuilds(clean, monkeypatch):
    draft = _draft()
    session_id = loop.start_session(draft, who="ana")
    start = _seq(draft)
    _set(draft, "min_mqs", 20, AGENT, "model")
    [change] = decisions.changes_since(draft, start, who=AGENT)
    rebuilt = []
    monkeypatch.setattr("mendel_agent.direct._rebuild", lambda *a: rebuilt.append(a))
    client = TestClient(create_app())
    answered = client.post(f"/api/pipeline/authoring/{session_id}/revoke",
                           json={"revisions": [change["revision"]], "since": start})
    assert answered.status_code == 200, answered.text
    assert _value(draft, "min_mqs")[0] is None and rebuilt
    again = client.post(f"/api/pipeline/authoring/{session_id}/revoke",
                        json={"revisions": [change["revision"]], "since": start})
    assert again.status_code == 409 and "MI0233" in again.text


class _FailsAfter:
    """Answers with `first`, then fails the way an unreachable provider does."""

    def __init__(self, first):
        self.first, self.sent = first, []

    def converse(self, access, messages, tools, *, tool_choice=None, cache_key=None,
                 on_delta=None):
        from comeni_ai.client import ModelUnavailableError
        from comeni_core.diagnostics import coded

        self.sent.append(messages)
        if len(self.sent) == 1:
            return self.first
        raise ModelUnavailableError(coded("MA0007", "fake: unreachable"))


def _built_then_failing_switch(monkeypatch):
    draft = _draft()
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(draft, who="ana")
    first = loop.add_person_turn(session_id, "build it")
    loop.run_turn(session_id, first, transport=ScriptedAgentTransport([
        AgentReply(calls=[ToolCall(id="b0", name="resolve", arguments={})]),
        AgentReply(text="Built.")]))
    seq = loop.add_person_turn(session_id, "use HISAT2")
    loop.run_turn(session_id, seq, transport=_FailsAfter(AgentReply(calls=[
        ToolCall(id="c", name="choose_tool", arguments={
            "type_id": "alignment.bam", "contract": HISAT2, "because": "little memory"})])))
    return draft, session_id, seq


def test_a_failed_turn_that_changed_the_pipeline_rebuilds_it(clean, monkeypatch):
    from mendel_api.services import builds

    draft, session_id, seq = _built_then_failing_switch(monkeypatch)
    built = builds.current(draft).pipeline
    said = json.dumps(built.model_dump(mode="json")).lower()
    assert "hisat2" in said, "the canvas shows what the decisions say"


def test_retry_goes_on_from_a_failed_turn_that_changed_something(clean, monkeypatch):
    import asyncio

    from mendel_agent import chat
    from mendel_api import jobs

    draft, session_id, seq = _built_then_failing_switch(monkeypatch)
    queued = []

    async def enqueue(name, *args, **kwargs):
        queued.append(args)
        return True

    monkeypatch.setattr(jobs, "enqueue", enqueue)
    asyncio.run(chat.retry(session_id, seq))
    assert queued[-1] == (loop.conversation_of(session_id), seq, False), \
        "it goes on, holding nothing back"
    kept = [e["name"] for e in record.events(loop.conversation_of(session_id))
            if e["kind"] == "tool_result" and e["turn"] == seq]
    assert kept == ["choose_tool"], "what the turn did is kept"
    script = ScriptedAgentTransport([AgentReply(text="Switched to HISAT2.")])
    assert loop.run_turn(session_id, seq, transport=script, resume=False) == "answered"
    assert '"name": "choose_tool"' in json.dumps(script.sent[0]) or \
        any(m.get("tool_calls") for m in script.sent[0]), "the model reads what it already did"


def test_the_session_says_which_changes_can_still_be_taken_back(clean, monkeypatch):
    draft = _draft()
    session_id = loop.start_session(draft, who="ana")
    start = _seq(draft)
    _set(draft, "min_mqs", 20, AGENT, "model")
    [change] = decisions.changes_since(draft, start, who=AGENT)
    from comeni_ai.agent.events import Card

    record.PostgresRedisSink(loop.conversation_of(session_id)).emit(Card(
        turn=1, card="files_changed", body={"since": start, "changes": [change]}))
    client = TestClient(create_app())
    assert client.get(f"/api/pipeline/authoring/{session_id}").json()["revocable"] == [
        change["revision"]]
    monkeypatch.setattr("mendel_agent.direct._rebuild", lambda *a: None)
    client.post(f"/api/pipeline/authoring/{session_id}/revoke",
                json={"revisions": [change["revision"]], "since": start})
    assert client.get(f"/api/pipeline/authoring/{session_id}").json()["revocable"] == []


def test_a_fact_the_agent_recorded_is_listed_with_its_value_and_can_be_taken_back(clean):
    draft = _draft()
    before = [f for f in decisions.read(draft).facts if f.subject == "read_length"]
    start = _seq(draft)
    changes.apply(draft, DecisionChange(kind="measurement", subject="read_length", value=151,
                                        actor="model"), who=AGENT)
    [fact] = [c for c in decisions.changes_since(draft, start, who=AGENT) if c["family"] == "fact"]
    assert fact["key"] == "read_length" and fact["after"]["value"] == 151
    changes.restore(draft, [fact["revision"]], start, who="ana")
    after = [f for f in decisions.read(draft).facts if f.subject == "read_length"]
    assert [f.value for f in after] == [f.value for f in before], "as it stood before the turn"


# ── undo carries every decision field (audit 5) ──────────────────────────────────────────

PROVENANCE = {"id", "draft_id", "subject_id", "seq", "at", "who", "actor_kind", "action",
              "because", "heard", "heard_seq", "proposal_id", "turn_id", "legacy"}
"""Who made a revision, when and why: never carried by an undo, which is the person's own."""


def test_every_column_of_an_undoable_decision_is_carried_or_named_provenance():
    """A column added to a revision and to neither list is lost by every undo, which is how a
    want's order was (audit 5)."""
    families = {family: decisions._FAMILIES[family] for family in decisions._REVOCABLE}
    assert families
    for family, (_subject, revision) in families.items():
        columns = {c.name for c in revision.__table__.columns}
        assert columns - PROVENANCE == set(decisions._REVOCABLE[family]), family


def test_undoing_an_ai_change_to_a_want_keeps_its_order(clean):
    from mendel_api.decision_models import PipelineWant, PipelineWantRevision

    draft = _draft()
    with session_scope() as db:
        want = db.query(PipelineWant).filter_by(draft_id=draft).first()
        type_id = want.subject_key
        db.get(PipelineWantRevision, want.current_id).states_order = 0
    start = _seq(draft)
    decisions.require_states(draft, type_id, [], who=AGENT, actor_kind="model")
    [change] = decisions.changes_since(draft, start, who=AGENT)
    changes.restore(draft, [change["revision"]], start, who="ana")
    with session_scope() as db:
        want = db.query(PipelineWant).filter_by(draft_id=draft, subject_key=type_id).one()
        assert db.get(PipelineWantRevision, want.current_id).states_order == 0
