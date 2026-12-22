"""A run lost or starting is an event the fold reads (audit 4, X6): `lost` was written on the
row outside the fold, so the report and telemetry, which replay events, said `running`."""

import pytest
from wiener_core.events import EventKind, RunEvent, admit, launched, lost
from wiener_core.state import RunPhase, replay, restore


def _e(kind: EventKind, seq: int) -> RunEvent:
    return RunEvent(kind=kind, run_id="r", at_ms=1000 + seq, seq=seq)


STARTED, DONE, COMPLETED = (_e(EventKind.STARTED, 0), _e(EventKind.PROCESS_COMPLETED, 3),
                            _e(EventKind.COMPLETED, 4))


@pytest.mark.parametrize(("events", "phase"), [
    ([STARTED, lost("r", 2000, 1)], RunPhase.LOST),
    ([STARTED, lost("r", 2000, 1), DONE], RunPhase.RUNNING),
    ([launched("r", 900, 0)], RunPhase.LAUNCHING),
    ([launched("r", 900, 0), _e(EventKind.STARTED, 1)], RunPhase.RUNNING),
    ([launched("r", 900, 0), lost("r", 2000, 1)], RunPhase.LOST),
    ([STARTED, lost("r", 2000, 1), DONE, COMPLETED], RunPhase.SUCCEEDED),
])
def test_the_fold_says_lost_and_launching(events, phase):
    state = replay(events)
    assert state.phase is phase
    again = restore(run_id=state.run_id, tasks=state.tasks, last_seq=state.last_seq,
                    last_activity_ms=state.last_activity_ms, started_at_ms=state.started_at_ms,
                    ended_at_ms=state.ended_at_ms, terminal_seen=state.terminal_seen,
                    run_succeeded=state.run_succeeded, phase=state.phase)
    assert again == state


def test_lost_is_not_an_end():
    assert replay([STARTED, lost("r", 2000, 1)]).ended_at_ms is None


@pytest.mark.parametrize("kind", ["lost", "launched"])
def test_the_network_cannot_say_lost_or_launched(kind):
    with pytest.raises(ValueError):
        admit({"event": kind, "runId": "r", "utcTime": "2026-12-22T00:00:00Z"}, "r", 0)
