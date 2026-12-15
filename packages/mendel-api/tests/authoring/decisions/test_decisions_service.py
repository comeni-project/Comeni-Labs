"""The goal and its factual history read the same selected revisions."""

from importlib import import_module

import pytest
from comeni_core.goal.asked import Goal
from comeni_core.plan.draft import DraftGraph
from mendel_api.db import session_scope, transaction
from mendel_api.models import PipelineDraft
from mendel_api.services import drafts
from mendel_api_tests.database import reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="needs throwaway Postgres")


def _service():
    return import_module("mendel_api.services.decisions")


def test_corrected_fact_is_the_current_goal_and_has_both_values_in_history():
    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.import_goal(draft, Goal.model_validate({"profile": {"read_length": 150}}), who="ana")
    service.set_fact(draft, "read_length", 100, who="ana")
    assert service.goal(draft).profile.get("read_length") == 100
    history = service.history(draft, "read_length")
    assert [entry["value"] for entry in history if entry["selected"]] == [150, 100]
    assert history[-1]["origin"] == "person_said"


def test_unused_measurement_is_visible_without_replacing_a_told_fact():
    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    observed = service.observe(draft, "read_length", 100, origin="measured")
    assert service.goal(draft).profile.get("read_length") == 150
    [unused] = [entry for entry in service.history(draft, "read_length") if not entry["selected"]]
    assert unused["value"] == 100 and unused["observation_id"] == observed
    service.select_observation(draft, "read_length", observed, who="ana")
    [fact] = service.goal(draft).profile.measurements
    assert fact.value == 100 and fact.source.value == "measured"


def test_retraction_removes_current_value_without_erasing_history():
    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    service.set_fact(draft, "read_length", None, who="ana")
    assert service.goal(draft).profile.get("read_length") is None
    assert [
        entry["value"] for entry in service.history(draft, "read_length") if entry["selected"]
    ] == [150, None]


def test_bad_correction_and_transaction_failure_leave_goal_and_history_unchanged():
    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    with pytest.raises(ValueError):
        service.set_fact(draft, "read_length", "nonsense", who="ana")
    with pytest.raises(RuntimeError), transaction():
        service.set_fact(draft, "read_length", 100, who="ana")
        raise RuntimeError("late failure")
    assert service.goal(draft).profile.get("read_length") == 150
    assert len([e for e in service.history(draft, "read_length") if e["selected"]]) == 1


def test_one_action_changes_the_decision_revision_once_and_stale_answer_is_refused():
    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    with transaction():
        service.set_fact(draft, "read_length", 150, who="ana")
        service.set_fact(draft, "paired", True, who="ana")
    with session_scope() as db:
        assert db.get(PipelineDraft, draft).decision_revision == 1
    with pytest.raises(ValueError, match="MI0201"):
        service.set_fact(draft, "read_length", 100, who="ana", expected_revision=0)
    assert service.goal(draft).profile.get("read_length") == 150


def test_a_draft_cannot_select_another_drafts_ungranted_evidence():
    service = _service()
    first = drafts.create(DraftGraph(), "one", "ana")
    second = drafts.create(DraftGraph(), "two", "ana")
    observation = service.observe(first, "read_length", 100, origin="measured")
    with pytest.raises(ValueError, match="evidence"):
        service.select_observation(second, "read_length", observation, who="ana")
    assert service.goal(second).profile.measurements == []


def test_keeping_current_value_records_an_answer_without_changing_goal_revision():
    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    service.retain_fact(draft, "read_length", who="ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    with session_scope() as db:
        assert db.get(PipelineDraft, draft).decision_revision == 1
    history = service.history(draft, "read_length")
    assert [e["action"] for e in history] == ["select", "retain", "retain"]
    assert [e["current"] for e in history] == [False, False, True]


def test_concurrent_answers_with_the_same_revision_cannot_overwrite_each_other():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    gate = Barrier(2)

    def answer(value):
        gate.wait(timeout=5)
        try:
            service.set_fact(draft, "read_length", value, who="ana", expected_revision=1)
            return "selected"
        except ValueError as exc:
            assert "MI0201" in str(exc)
            return "stale"

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(answer, [100, 200]))
    assert sorted(results) == ["selected", "stale"]
    assert len(service.history(draft, "read_length")) == 2


def test_releasing_choices_and_withdrawing_input_changes_composed_goal():
    service = _service()
    draft = drafts.create(DraftGraph(), "choices", "ana")
    goal = Goal.model_validate(
        {
            "have": [{"type_id": "reads.fastq", "name": "reads"}],
            "want": ["reads.fastq"],
            "constraints": {
                "params": [{"name": "threads", "value": 4}],
                "producers": [{"site": {"type_id": "reads.fastq"}, "contract": "lab/trim@1.0.0"}],
            },
        }
    )
    service.import_goal(draft, goal, who="ana")
    service.withdraw_input(draft, "reads", who="ana")
    service.release_parameter(draft, "threads", who="ana")
    service.release_producer(draft, goal.constraints.producers[0].site, who="ana")
    current = service.goal(draft)
    assert not current.have and not current.constraints.params and not current.constraints.producers
    service.import_goal(draft, goal, who="ana")
    assert service.goal(draft) == goal


def test_history_is_ordered_by_sequence_even_when_operation_times_are_equal(monkeypatch):
    from datetime import UTC, datetime

    service = _service()

    class FixedClock:
        @staticmethod
        def now(_tz):
            return datetime(2026, 10, 11, tzinfo=UTC)

    monkeypatch.setattr(service, "datetime", FixedClock)
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    service.observe(draft, "read_length", 100)
    service.set_fact(draft, "read_length", None, who="ana")
    history = service.history(draft, "read_length")
    assert [e["value"] for e in history] == [150, 100, None]
    assert len({e["at"] for e in history}) == 1


def test_reordering_selected_inputs_updates_goal_and_decision_revision():
    service = _service()
    draft = drafts.create(DraftGraph(), "order", "ana")
    first = Goal.model_validate(
        {"have": [{"type_id": "reads.fastq", "name": "a"}, {"type_id": "reads.fastq", "name": "b"}]}
    )
    service.import_goal(draft, first, who="ana")
    second = first.model_copy(update={"have": list(reversed(first.have))})
    service.import_goal(draft, second, who="ana")
    assert service.goal(draft) == second
    with session_scope() as db:
        assert db.get(PipelineDraft, draft).decision_revision == 2


def test_reviews_are_retained_rows_with_real_actor_kind():
    import json

    from mendel_api.models import PipelineReviewRevision
    from mendel_authoring.blueprint import Blueprint
    from mendel_authoring.decisions import ActorKind
    from sqlalchemy import select
    from support.paths import PACKAGES

    service = _service()
    draft = drafts.create(DraftGraph(), "reviews", "ana")
    fixture = PACKAGES / "mendel-authoring/tests/fixtures/blueprint-star.json"
    before = Blueprint.model_validate(json.loads(fixture.read_text()))
    node = before.order[0]
    service.record_review(draft, before, node, who="engine", actor_kind=ActorKind.RESOLVER)
    [reviewed] = service.reviews(draft)
    assert reviewed.actor_kind is ActorKind.RESOLVER and reviewed.by == "engine"
    with session_scope() as db:
        revisions = db.scalars(
            select(PipelineReviewRevision)
            .where(PipelineReviewRevision.draft_id == draft)
            .order_by(PipelineReviewRevision.seq)
        ).all()
        assert [r.status for r in revisions] == ["reviewed"]
        assert revisions[0].who == "engine" and revisions[0].actor_kind == "resolver"
        assert db.get(PipelineDraft, draft).decision_revision == 0


def test_persisted_goal_keeps_required_state_order_independent_of_wants():
    service = _service()
    draft = drafts.create(DraftGraph(), "ordered constraints", "ana")
    goal = Goal(
        want=["counts.matrix", "alignment.bam"],
        constraints={
            "required_states": [
                {"type_id": "alignment.bam", "states": ["coordinate_sorted"]},
                {"type_id": "counts.matrix", "states": ["gene_level"]},
            ]
        },
    )
    service.import_goal(draft, goal, who="ana")
    assert service.goal(draft).model_dump(mode="json") == goal.model_dump(mode="json")


def _statements(during) -> list[str]:
    """Every SQL statement `during()` sends, as text."""
    from mendel_api.db import engine
    from sqlalchemy import event

    sent = []

    def heard(conn, cursor, statement, parameters, context, executemany):
        sent.append(statement)

    event.listen(engine, "before_cursor_execute", heard)
    try:
        during()
    finally:
        event.remove(engine, "before_cursor_execute", heard)
    return sent


def test_reading_the_decisions_locks_nothing():
    """#561. `read()` and `revision()` took `FOR UPDATE` on the draft row, and the page polls a
    read every 1.5 s while the agent works, so reads and writes on a draft queued behind each
    other. A read takes no lock; writes still check the revision they expected."""
    service = _service()
    draft = drafts.create(DraftGraph(), "reads", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    sent = _statements(lambda: (service.read(draft), service.revision(draft)))
    assert sent, "no statement captured: this would check nothing"
    assert not [s for s in sent if "FOR UPDATE" in s.upper()]


def test_reading_more_facts_sends_no_more_statements():
    """#561. Each fact's observation was its own `SELECT`, so a read cost one statement per
    fact. They are read together, as `heard_of` reads them."""
    service = _service()
    draft = drafts.create(DraftGraph(), "facts", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    one = len(_statements(lambda: service.read(draft)))
    service.set_fact(draft, "paired", True, who="ana")
    service.set_fact(draft, "strandedness", "reverse", who="ana")
    service.set_fact(draft, "organism", "homo_sapiens", who="ana")
    assert len(service.read(draft).facts) >= 4
    assert len(_statements(lambda: service.read(draft))) == one


def test_reads_in_one_request_decide_once_per_revision():
    """#561. One change request read the decisions 8 to 10 times, each a dozen statements. In a
    request's memo they are decided once per decision revision: a later read costs the
    revision and the data, and a write moves the revision, so nothing stale is served."""
    service = _service()
    draft = drafts.create(DraftGraph(), "memo", "ana")
    service.set_fact(draft, "read_length", 150, who="ana")
    with service.remembered():
        first = len(_statements(lambda: service.read(draft)))
        again = len(_statements(lambda: service.read(draft)))
        assert again < first and again <= 2, (first, again)
        service.set_fact(draft, "read_length", 100, who="ana")
        assert service.goal(draft).profile.get("read_length") == 100
    assert len(_statements(lambda: service.read(draft))) == first, "outside a request, no memo"


def test_every_http_request_has_its_own_memo():
    """#561. The memo is opened per request by `main`, and a sync route, which FastAPI runs in a
    thread, sees it; two requests never share one."""
    from fastapi.testclient import TestClient
    from mendel_agent.main import create_app

    service = _service()
    app = create_app()
    seen = []

    def probe() -> dict:
        memo = service._MEMO.get()
        seen.append(memo)
        return {"memo": memo is not None}

    app.add_api_route("/probe", probe)
    client = TestClient(app)
    assert client.get("/probe").json() == {"memo": True}
    assert client.get("/probe").json() == {"memo": True}
    assert seen[0] is not seen[1]


def _authored_goal():
    return Goal.model_validate(
        {
            "have": [{"type_id": "reads.fastq", "name": "reads"}],
            "want": ["reads.fastq"],
            "constraints": {
                "params": [
                    {"name": "threads", "value": 4},
                    {"name": "min_len", "value": 20, "by": "model", "because": "short reads"},
                ],
                "producers": [{"site": {"type_id": "reads.fastq"}, "contract": "lab/trim@1.0.0",
                               "by": "model", "because": "the only trimmer"}],
            },
        }
    )


def test_an_imported_file_keeps_who_chose_each_value_and_why():
    """#521: a saved pipeline opened again keeps the AI's choices as the AI's."""
    service = _service()
    draft = drafts.create(DraftGraph(), "imported", "ana")
    service.import_goal(draft, _authored_goal(), who="ana", keep_authors=True)
    decided = service.read(draft)
    by_name = {p.name: (p.by, p.because) for p in decided.parameters}
    assert by_name == {"threads": ("person", ""), "min_len": ("model", "short reads")}
    [pin] = decided.producers
    assert (pin.by, pin.because) == ("model", "the only trimmer")
    assert service.goal(draft) == _authored_goal()


def test_an_imported_goal_is_the_importers_unless_authors_are_kept():
    service = _service()
    draft = drafts.create(DraftGraph(), "imported", "ana")
    service.import_goal(draft, _authored_goal(), who="ana")
    decided = service.read(draft)
    assert decided.parameters and decided.producers
    assert all(p.by == "person" for p in [*decided.parameters, *decided.producers])
