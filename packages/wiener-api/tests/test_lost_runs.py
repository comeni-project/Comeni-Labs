"""A lost or launching run is an event the fold reads (audit 4, X6)."""

from wiener_api.services import projection, telemetry
from wiener_api.settings import settings
from wiener_core.events import EventKind, RunEvent
from wiener_core.state import RunPhase


def _event(run_id: str, kind: EventKind, seq: int) -> RunEvent:
    return RunEvent(kind=kind, run_id=run_id, at_ms=1000 + seq, seq=seq)


def test_a_lost_run_reads_lost_when_restored(session, a_run):
    projection.append(session, settings.lab_id, a_run.id, _event(a_run.id, EventKind.STARTED, 0))
    projection.give_up(session, settings.lab_id, a_run.id, 9000)
    assert projection.restored(session, settings.lab_id, a_run.id).phase is RunPhase.LOST
    assert projection.state_of(session, settings.lab_id, a_run.id).phase is RunPhase.LOST


def test_a_recovered_run_exports_one_outcome(session, a_run, monkeypatch):
    exported, gauge, ends = [], [], []
    monkeypatch.setattr(telemetry, "configure", lambda: True)
    monkeypatch.setattr(telemetry, "export", lambda state, pipeline: exported.append(state.phase))
    monkeypatch.setattr(telemetry, "in_flight", lambda step, pipeline: gauge.append(step))
    monkeypatch.setattr(projection.stream, "publish",
                        lambda run_id, event, ended=False: ends.append(ended))
    lab, run = settings.lab_id, a_run.id
    projection.append(session, lab, run, _event(run, EventKind.STARTED, 0))
    projection.give_up(session, lab, run, 5000)
    projection.append(session, lab, run, _event(run, EventKind.PROCESS_COMPLETED, 2))
    projection.append(session, lab, run, _event(run, EventKind.COMPLETED, 3))
    assert exported == [RunPhase.SUCCEEDED]
    assert sum(gauge) == 0 and gauge == [1, -1, 1, -1]
    assert ends == [False, False, False, True]


def test_a_run_is_not_launched_twice(session, a_run):
    assert projection.mark_launched(session, settings.lab_id, a_run.id, 1000) is not None
    session.commit()
    assert projection.mark_launched(session, settings.lab_id, a_run.id, 1001) is None
