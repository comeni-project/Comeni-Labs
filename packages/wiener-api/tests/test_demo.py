"""Demo runs go through Wiener's fold (audit 4, X14): the seed wrote phases and task statuses in
SQL by hand, so a demo run's stored state disagreed with its own events."""

from wiener_api import demo, repository
from wiener_api.services import projection
from wiener_api.settings import settings
from wiener_core.events import EventKind, RunEvent
from wiener_core.state import replay
from wiener_rows import an_artifact


def _runs(session) -> demo.DemoRuns:
    trace = {"task_id": 1, "process": "STAR_ALIGN", "name": "STAR_ALIGN (demo)",
             "status": "COMPLETED", "exit": 0, "attempt": 1, "start_ms": 2000,
             "complete_ms": 3000, "hash": "demo/000001", "tag": "sample_01"}
    events = [RunEvent(kind=EventKind.STARTED, run_id="d" * 32, at_ms=1000, seq=0),
              RunEvent.model_validate({"kind": "process_completed", "run_id": "d" * 32,
                                       "at_ms": 3000, "seq": 1, "trace": trace}),
              RunEvent.model_validate({"kind": "completed", "run_id": "d" * 32, "at_ms": 4000,
                                       "seq": 2, "manifest": {"success": True}})]
    return demo.DemoRuns(runs=[demo.DemoRun(
        run_id="d" * 32, artifact_id=an_artifact(session), name="rnaseq-demo-1",
        submitted_at_ms=900, events=events)])


def test_a_replayed_demo_run_matches_the_fold(session):
    runs = _runs(session)
    assert demo.replay(session, settings.lab_id, runs) == ["d" * 32]
    folded = replay(runs.runs[0].events)
    row = repository.run(session, settings.lab_id, "d" * 32)
    assert (row.phase, row.run_succeeded, row.last_seq, row.started_at_ms) == (
        folded.phase, folded.run_succeeded, folded.last_seq, folded.started_at_ms)
    assert projection.restored(session, settings.lab_id, "d" * 32).tasks == folded.tasks
    demo.replay(session, settings.lab_id, runs)
    assert repository.run(session, settings.lab_id, "d" * 32).last_seq == folded.last_seq
