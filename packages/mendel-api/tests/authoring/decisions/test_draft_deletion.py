"""Deleting a draft leaves nothing that names it, keeps the record that its model calls happened,
and leaves a fork of it whole (Part H spec §5.1)."""

from datetime import UTC, datetime

import pytest
import sqlalchemy as sa
from mendel_api.db import Base, session_scope
from mendel_api.models import AiInvocation, GateRun, PipelineAuthoringSession, PipelineDraft
from mendel_api.services import deletion, session
from mendel_api.settings import settings
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")


def _draft_of(sid: str) -> str:
    with session_scope() as db:
        return db.get(PipelineAuthoringSession, sid).draft_id


def _conversation(sid: str) -> str:
    with session_scope() as db:
        return db.get(PipelineAuthoringSession, sid).conversation_id


def _naming(draft_id: str, sessions: list[str], conversations: list[str]) -> dict[str, int]:
    """Every row in every table that names the draft, one of its sessions or their
    conversations — except `ai_invocation`, whose rows are kept on purpose."""
    found = {}
    with session_scope() as db:
        for table in Base.metadata.tables.values():
            keyed = (("draft_id", [draft_id]), ("session_id", sessions),
                     ("conversation_id", conversations))
            if table.name == "agent_conversation":
                keyed = (("id", conversations),)
            for column, ids in keyed:
                if column in table.c and table.name != "ai_invocation" and ids:
                    n = db.scalar(
                        sa.select(sa.func.count())
                        .select_from(table)
                        .where(table.c[column].in_(ids))
                    )
                    if n:
                        found[table.name] = n
        if db.get(PipelineDraft, draft_id):
            found["pipeline_draft"] = 1
    return found


def _call(sid: str, id: str = "inv-del") -> None:
    with session_scope() as db:
        db.add(
            AiInvocation(
                id=id,
                agent="builder",
                purpose="ask",
                model="m",
                prompt_id="p",
                prompt_digest="d",
                state="succeeded",
                started_at=datetime.now(UTC),
                response="the sample says R1",
                conversation_id=sid,
            )
        )


def test_a_deleted_draft_leaves_no_row_and_no_directory(authoring_case):
    draft_id = _draft_of(authoring_case.session_id)
    ids = [authoring_case.session_id], [_conversation(authoring_case.session_id)]
    (settings.draft_root / draft_id).mkdir(parents=True, exist_ok=True)
    assert _naming(draft_id, *ids), "the walk wrote nothing — measuring nothing"
    deletion.delete_draft(draft_id)
    assert _naming(draft_id, *ids) == {}
    assert not (settings.draft_root / draft_id).exists()


def test_a_draft_holding_every_kind_of_decision_is_deleted(authoring_case):
    """Deletion kept its own list of decision tables, and missed the five added with the one
    builder (role, exclusion, source, optional input, whole): an analysis where a person kept a
    tool whole could not be deleted (`RESTRICT`). Found reviewing 0.1.5, which puts Delete on
    Home."""
    from mendel_api.services import decisions

    draft_id = _draft_of(authoring_case.session_id)
    ids = [authoring_case.session_id], [_conversation(authoring_case.session_id)]
    decisions.keep_whole(draft_id, "nf-core/fastqc@0.12.1", who="t")
    assert "pipeline_whole" in _naming(draft_id, *ids), "measuring nothing"
    deletion.delete_draft(draft_id)
    assert _naming(draft_id, *ids) == {}


def test_its_model_calls_keep_their_record_and_lose_their_text(authoring_case):
    _call(_conversation(authoring_case.session_id))
    deletion.delete_draft(_draft_of(authoring_case.session_id))
    with session_scope() as db:
        call = db.get(AiInvocation, "inv-del")
        assert call is not None and call.response is None
        assert call.response_cleared == "deleted" and call.model == "m"


def test_a_draft_with_a_gate_running_is_refused(authoring_case):
    draft_id = _draft_of(authoring_case.session_id)
    with session_scope() as db:
        db.add(
            GateRun(
                id="gate-live",
                draft_id=draft_id,
                who="t",
                gate="stub",
                state="running",
                queued_at=datetime.now(UTC),
            )
        )
    with pytest.raises(ValueError, match="MI0401"):
        deletion.delete_draft(draft_id)
    assert _naming(draft_id, [authoring_case.session_id],
                   [_conversation(authoring_case.session_id)])
    with session_scope() as db:
        db.execute(sa.delete(GateRun).where(GateRun.id == "gate-live"))


def test_the_route_deletes_and_a_second_delete_is_404(authoring_case):
    from fastapi.testclient import TestClient
    from mendel_agent.main import create_app

    client = TestClient(create_app())
    draft_id = _draft_of(authoring_case.session_id)
    assert client.delete(f"/api/pipeline/drafts/{draft_id}").status_code == 204
    assert client.delete(f"/api/pipeline/drafts/{draft_id}").status_code == 404


def test_a_session_reads_its_cleared_call_as_cleared(authoring_case):
    """The call panel says why a reply is empty rather than showing nothing."""
    _call(_conversation(authoring_case.session_id), "inv-kept")
    with session_scope() as db:
        deletion.clear_replies(db, AiInvocation.id == "inv-kept", "retention")
    calls = session.calls(authoring_case.session_id)
    cleared = next(c for c in calls if c["id"] == "inv-kept")
    assert cleared["response"] is None and cleared["cleared"] == "retention"


def test_a_reply_that_lands_after_its_draft_was_deleted_keeps_no_text(authoring_case):
    """Review finding 2: a model call already in flight when the draft goes must not leave the
    sample's quotes behind; its record is written cleared."""
    conversation_id = _conversation(authoring_case.session_id)
    deletion.delete_draft(_draft_of(authoring_case.session_id))
    _call(conversation_id, "inv-late")
    with session_scope() as db:
        late = db.get(AiInvocation, "inv-late")
        assert late.response is None and late.response_cleared == "deleted"


def test_a_reply_for_a_live_session_keeps_its_text(authoring_case):
    _call(_conversation(authoring_case.session_id), "inv-live")
    with session_scope() as db:
        assert db.get(AiInvocation, "inv-live").response == "the sample says R1"


def test_an_event_written_while_the_draft_is_deleted_does_not_fail_the_deletion(authoring_case):
    """Final review, issue 3: an event committed between deleting the events and deleting the
    conversation hit the conversation's foreign key, and the deletion failed. The conversation is
    locked first, so a write in flight finishes and goes with it."""
    import threading
    import time

    from mendel_api.db import engine

    conversation_id = _conversation(authoring_case.session_id)
    draft_id = _draft_of(authoring_case.session_id)
    failures: list[BaseException] = []

    def delete() -> None:
        try:
            deletion.delete_draft(draft_id)
        except BaseException as error:  # noqa: BLE001 — reported by the assertion below
            failures.append(error)

    with engine.connect() as writing:
        writing.execute(sa.text("SELECT 1 FROM agent_conversation WHERE id = :c FOR UPDATE"),
                        {"c": conversation_id})
        writing.execute(sa.text(
            "INSERT INTO agent_event (conversation_id, seq, turn_seq, kind, body, at) "
            "VALUES (:c, 9999, 99, 'text', '{}', now())"), {"c": conversation_id})
        deleting = threading.Thread(target=delete)
        deleting.start()
        time.sleep(0.5)
        writing.commit()
    deleting.join(timeout=10)
    assert failures == []
    with session_scope() as db:
        assert db.scalar(sa.text("SELECT count(*) FROM agent_event WHERE conversation_id = :c"),
                         {"c": conversation_id}) == 0


def test_an_event_for_a_conversation_already_deleted_is_dropped():
    from comeni_ai.agent.events import Text
    from mendel_api.services import agent_record as record

    assert record.EventStore().append("no-such-conversation", Text(turn=1, text="late")) is None
