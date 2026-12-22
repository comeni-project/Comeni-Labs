"""The record, and the cache over it.

`run_event` is the source of truth; `state_of` replays it. `record` appends one event, folds it
into the cached projection, and returns the new state. Rebuilding from scratch is always legal
and is what `state_of` does — the cache exists so a page load does not fold three days of
events, not because the fold is untrustworthy.

**Every table access goes through `repository`** — A177. The plan wrote `select()` calls here
and `test_no_query_is_built_outside_the_repository` refused them, which is the guard doing the
job it was widened to do rather than an inconvenience routed around.
"""

import logging
from datetime import UTC, datetime

from redis.exceptions import RedisError
from sqlalchemy.orm import Session
from wiener_core.events import EventKind, RunEvent, admit, heartbeat, launched, lost
from wiener_core.state import (
    EMPTY,
    Attempt,
    RunPhase,
    RunState,
    TaskState,
    counts_of,
    fold_task,
    replay,
    restore,
)

from wiener_api import repository
from wiener_api.models import RunEventRow, RunTask
from wiener_api.services import stream, telemetry

log = logging.getLogger(__name__)

_PIPELINES: dict = {}
"""Read artifacts by path, oldest dropped first past 64 (#568)."""


def _artifact_pipeline(session, lab_id: str, run_id: str):
    """The run's own `pipeline.yml`: for `cicd.pipeline.name`, and for what the run may have
    measured (#465).

    Read from the artifact Wiener owns — §12 — so this reaches no Mendel package. Returns
    `None` when it cannot be read, and the name falls back to `unknown` rather than the export
    failing: a run whose artifact is unreadable is still a run worth having a trace for.
    """
    from comeni_core import yaml_strict
    from comeni_core.artifact.pipeline import Pipeline

    from wiener_api import repository
    from wiener_api.settings import settings

    row = repository.run(session, lab_id, run_id)
    if row is None:
        return None
    path = settings.artifact_root / row.artifact_id / "pipeline.yml"
    # **Read once per artifact** (#568): an artifact is never changed after upload, and `/graph`
    # and `/overview` parsed it on every 4 s poll, `append` up to three times at a run's end.
    # Only a pipeline that was read is kept; an unreadable one is tried again next time.
    if (kept := _PIPELINES.get(path)) is not None:
        return kept
    try:
        pipeline = Pipeline.model_validate(yaml_strict.load(path))
    except Exception:  # noqa: BLE001 — an unreadable artifact is not a reason to lose a trace
        return None
    if len(_PIPELINES) >= 64:
        _PIPELINES.pop(next(iter(_PIPELINES)))
    _PIPELINES[path] = pipeline
    return pipeline


def state_of(session: Session, lab_id: str, run_id: str) -> RunState:
    """The run, folded from its record. No cache is consulted and none is trusted. **The
    rebuild**, and the check on `restored`; never the ingest path (issue 282)."""
    return replay(RunEvent.model_validate(row.payload) for row in
                  repository.events(session, lab_id, run_id))


def _task_state(row: RunTask) -> TaskState:
    return TaskState(
        task_id=row.task_id, process=row.process, status=row.status,
        attempts=tuple(Attempt.model_validate(a) for a in row.attempts or ()),
        latest_exit=row.latest_exit,
        first_seen_ms=row.first_seen_ms if row.first_seen_ms is not None else row.last_change_ms,
        last_change_ms=row.last_change_ms,
    )


def _restore(run, run_id: str, tasks: dict[int, TaskState]) -> RunState:
    return restore(
        run_id=run_id if run.last_seq >= 0 else "",
        tasks=tasks,
        last_seq=run.last_seq,
        last_activity_ms=run.last_activity_ms,
        started_at_ms=run.started_at_ms,
        ended_at_ms=round(run.ended_at.timestamp() * 1000) if run.ended_at else None,
        terminal_seen=frozenset(EventKind(kind) for kind in run.terminal_seen or ()),
        run_succeeded=run.run_succeeded,
        phase=RunPhase(run.phase),
    )


def restored(session: Session, lab_id: str, run_id: str) -> RunState:
    """The run's state as the projection holds it, rebuilt without reading the record (issue
    282). `run` and `run_task` hold every fact the fold needs, so this equals `state_of` after
    every event — `test_the_projection_restores_the_folded_state_at_every_event` holds it to
    that. A run with no row has no projection: it is replayed."""
    run = repository.run(session, lab_id, run_id)
    if run is None:
        return state_of(session, lab_id, run_id)
    return _restore(run, run_id, {row.task_id: _task_state(row)
                                  for row in repository.tasks(session, lab_id, run_id)})


def _facts(session: Session, lab_id: str, run_id: str) -> RunState:
    """The run's own facts and counts, with no task loaded (#566): what `fold_task` folds
    against. The counts are counted in SQL from the same rows `restored` would load."""
    run = repository.run(session, lab_id, run_id)
    if run is None:
        return restored(session, lab_id, run_id).model_copy(update={"tasks": {}})
    head = _restore(run, run_id, {})
    return head.model_copy(update={
        "counts": counts_of(repository.task_statuses(session, lab_id, run_id))})


def next_seq(session: Session, lab_id: str, run_id: str) -> int:
    """The next `seq` for a run: the order Wiener received things in, which is the honest claim
    (§6.2), not the order Nextflow emitted them in, which nothing can promise over a network.

    **Taken under the run row's lock** (issue 282). It was `max + 1`
    with none, so the heartbeat and an ingest could take the same number and one of them failed
    on the primary key. The lock is held to the end of the transaction, so the writer that
    takes a number also appends it before the next can take one."""
    run = repository.run(session, lab_id, run_id, lock=True)
    if run is None:
        raise LookupError(f"no run {run_id}")
    return run.last_seq + 1


def record(session: Session, lab_id: str, run_id: str, payload: dict) -> RunState:
    """Admit one weblog body, append it to the record, and refresh the projections. When the
    run completes, what it measured is read into the record too (#465)."""
    seq = next_seq(session, lab_id, run_id)
    event = admit(payload, run_id=run_id, seq=seq)
    state = append(session, lab_id, run_id, event)
    if event.kind is EventKind.COMPLETED:
        state = _read_measured(session, lab_id, run_id, event.at_ms) or state
    return state


def read_measured(session: Session, lab_id: str, run_id: str) -> None:
    """Again, once a cluster's results are home: they were not when `completed` arrived."""
    if (run := repository.run(session, lab_id, run_id)) is not None and run.ended_at is not None:
        _read_measured(session, lab_id, run_id, round(run.ended_at.timestamp() * 1000))


def _read_measured(session: Session, lab_id: str, run_id: str, at_ms: int) -> RunState | None:
    """Each fact and decided value the run published, as Wiener's own `MEASURED` events.
    Once: a redelivered `completed` finds them recorded and adds none."""
    from wiener_core.events import measured as measured_event

    from wiener_api.services import launcher, measured

    # One row of that kind is the whole answer (#567): every event was read to look.
    if repository.events(session, lab_id, run_id, kind=EventKind.MEASURED, limit=1):
        return None
    pipeline = _artifact_pipeline(session, lab_id, run_id)
    if pipeline is None:
        return None
    facts, decided = measured.read(launcher.results_dir(run_id), pipeline)
    state = None
    # In a savepoint: whatever goes wrong here, the `completed` event already appended stays
    # recorded (Task 9 review).
    savepoint = session.begin_nested()
    try:
        for fact in facts:
            state = append(session, lab_id, run_id, measured_event(
                run_id, at_ms, next_seq(session, lab_id, run_id), fact=fact))
        for value in decided:
            state = append(session, lab_id, run_id, measured_event(
                run_id, at_ms, next_seq(session, lab_id, run_id), decided=value))
    except Exception:  # noqa: BLE001 — losing measurements must never lose the run's end
        savepoint.rollback()
        log.exception("run %s: completed, and its measurements could not be recorded", run_id)
        return None
    savepoint.commit()
    return state


def beat(session: Session, lab_id: str, run_id: str, at_ms: int) -> RunState:
    """Append the timer's heartbeat. **The only producer of one** — §6.1.

    `admit()` refuses a heartbeat from the network (MW0002), so this is the whole of that
    kind's provenance on the server, and it goes through the same `append` as everything else:
    the record does not gain a second way in.

    It is not a sign of life. `fold` ignores it for `last_activity_ms`, which is what lets a
    quiet run be told apart from a dead one.
    """
    seq = next_seq(session, lab_id, run_id)
    return append(session, lab_id, run_id, heartbeat(run_id=run_id, at_ms=at_ms, seq=seq))


def _label(row, event: RunEvent) -> None:
    """A200. The laboratory's own words, written from the admitted event and nowhere else.

    **This is the only place in Wiener a lab string is projected**, and it is here rather than
    in `wiener_core` on purpose: `fold()` keeps none of `tag`, `name`, `hash` or `workdir`, so
    §8's claim that no lab string can become a span attribute is structural rather than a rule
    somebody has to remember. `test_the_fold_is_where_the_lab_strings_stop` passes untouched.

    One entry per attempt, keyed by `n` and merged — the same convergence rule the fold uses,
    so a redelivered body does not append a second copy.
    """
    trace = event.trace
    if row is None or trace is None:
        return
    by_n = {entry["n"]: entry for entry in (row.labels or [])}
    by_n[trace.attempt] = {"n": trace.attempt, "tag": trace.tag,
                           "name": trace.name, "hash": trace.hash,
                           "workdir": trace.workdir}
    row.labels = [by_n[n] for n in sorted(by_n)]
    # The latest attempt's tag, lifted into its own column so `_tasks_query` can filter on it
    # without reading one JSON document per row. **Read from `row.labels`, not from `trace`**:
    # events can arrive out of order, and `TaskOut.tag` answers `labels[-1]`, so taking it from
    # anywhere else lets the filter and the cell that displays it disagree.
    row.tag = row.labels[-1].get("tag")


def _update_task(session: Session, lab_id: str, run_id: str, existing: RunTask | None,
                 task: TaskState | None, event: RunEvent) -> None:
    """Refresh the projection for the one task described by `event`, if any. Only this
    event's task is written; rewriting every task made ingest O(tasks) writes."""
    if task is None:
        return
    if existing is None:
        existing = RunTask(run_id=run_id, task_id=task.task_id)
        repository.add(session, lab_id, existing)
    existing.process, existing.status = task.process, task.status
    existing.attempts = [a.model_dump(mode="json") for a in task.attempts]
    existing.latest_exit = task.latest_exit
    existing.last_change_ms = task.last_change_ms
    existing.first_seen_ms = task.first_seen_ms

    # The latest attempt's numbers are indexes for sorting; the attempt blob stays authoritative.
    latest = task.attempts[-1] if task.attempts else None
    existing.peak_rss_bytes = latest.peak_rss_bytes if latest else None
    existing.realtime_ms = latest.realtime_ms if latest else None
    existing.pct_cpu = latest.pct_cpu if latest else None

    # Labels are not part of the fold, so only the admitted event can add them to the projection.
    _label(existing, event)


def append(session: Session, lab_id: str, run_id: str, event: RunEvent) -> RunState:
    """Persist one admitted event, fold it, refresh the projections, publish the tail.

    Returns the run's facts and counts after the event, **with no tasks** (#566): no caller
    reads them, and loading them is the O(tasks) cost this path avoids. `restored` has them."""
    seq = event.seq

    # **`prior` is read BEFORE the row is written.** It used to be read after, so `state_of`
    # replayed the event that had just been inserted: `fold(prior, event)` was a no-op every
    # time (`seq <= last_seq`), `prior` and `state` were always equal, and every ingest replayed
    # the whole run. The state came out right, which is why nothing noticed — the replay was
    # doing the fold's job at O(events) per event, and §7.1 says the projection exists precisely
    # so nothing has to fold three days of events.
    #
    # Found by a gauge that went up and never came down: nothing can see a transition when
    # before and after are the same value.
    #
    # **Restored, not replayed** (issue 282): the replay above was O(events) per event. The
    # projection holds every fact the fold needs, so the state before this event is rebuilt
    # from it; `state_of` is the rebuild and the check, never this path.
    #
    # **And only the task the event touches** (#566): restoring every task was O(tasks) per
    # event. `fold_task` folds against the run's facts and that one task, and
    # `test_folding_one_task_is_folding_the_run` holds it equal to `fold`.
    touched = event.trace.task_id if event.trace is not None else None
    task_row = repository.task(session, lab_id, run_id, touched) if touched is not None else None
    prior = _facts(session, lab_id, run_id) if seq else EMPTY

    repository.add(session, lab_id, RunEventRow(
        run_id=run_id, seq=seq, kind=event.kind, at_ms=event.at_ms,
        payload=event.model_dump(mode="json"), received_at=datetime.now(UTC),
    ))

    state, task = fold_task(prior, _task_state(task_row) if task_row is not None else None, event)

    if (row := repository.run(session, lab_id, run_id)) is not None:
        row.phase = state.phase
        if state.ended_at_ms:
            row.ended_at = datetime.fromtimestamp(state.ended_at_ms / 1000, UTC)
        row.last_seq = state.last_seq
        row.last_activity_ms = state.last_activity_ms
        row.started_at_ms = state.started_at_ms
        row.terminal_seen = sorted(kind.value for kind in state.terminal_seen)
        row.run_succeeded = state.run_succeeded

    _update_task(session, lab_id, run_id, task_row, task, event)

    session.flush()
    # **After the flush and never before.** A stream entry for an event Postgres has not
    # accepted is a tail that disagrees with the record, and the record is what a reload
    # rebuilds from — so a browser would see something that no longer exists.
    if state.phase is RunPhase.RUNNING and prior.phase is not RunPhase.RUNNING:
        # **A run becomes active once, when Nextflow says it started.** Not at submit: a queued
        # run that never launches would leave the gauge permanently one too high, and a gauge
        # that only goes up is worse than no gauge.
        telemetry.in_flight(+1, _artifact_pipeline(session, lab_id, run_id))

    if prior.phase is RunPhase.RUNNING and state.phase is not RunPhase.RUNNING:
        # Running no more: it ended, or the worker gave up on it (`LOST`). A lost run that speaks
        # again is counted again by the rule above (audit 4, X6).
        telemetry.in_flight(-1, _artifact_pipeline(session, lab_id, run_id))

    # **Exported once, when the run truly ends**: the first terminal event (audit 4, X6). Being
    # given up on is not an end, since a lost run may come back; and a run's measurements,
    # appended after its end, are not Nextflow telling Wiener how it went (#465).
    if state.terminal_seen and not prior.terminal_seen:
        # **After the flush, like the stream publish, and for the same reason**: telemetry for
        # an event Postgres has not accepted disagrees with the record. Failing to export must
        # not fail the ingest — §8 is that the backend is a lens and the record is not.
        #
        # The spans are per task, so only here, at a run's end and with telemetry on, is every
        # task loaded: after the flush, the projection is this state with its tasks.
        try:
            if telemetry.configure():
                telemetry.export(restored(session, lab_id, run_id),
                                 _artifact_pipeline(session, lab_id, run_id))
        except Exception as exc:  # noqa: BLE001 — a lens that breaks must not lose an event
            log.warning("run %s: recorded but not exported: %s", run_id, exc)

    try:
        stream.publish(run_id, event, ended=bool(state.terminal_seen))
    except RedisError as exc:
        # **The tail is lossy by design; the record is not.** Losing Redis must not lose an
        # event, so this cannot raise — but a dead tail that nobody notices is a console that
        # silently stops updating, so it does not pass quietly either.
        log.warning("run %s: event %s recorded but not published: %s", run_id, event.seq, exc)
    return state


def give_up(session: Session, lab_id: str, run_id: str, at_ms: int) -> RunState:
    """The worker giving up on a quiet run (§17): recorded as a `LOST` event, so everything that
    replays the run says lost, and a later Nextflow event brings it back (audit 4, X6)."""
    seq = next_seq(session, lab_id, run_id)
    return append(session, lab_id, run_id, lost(run_id, at_ms, seq))


def mark_launched(session: Session, lab_id: str, run_id: str, at_ms: int):
    """Take a queued run to launch it: the row locked and checked still `queued`, so two workers
    never launch one run, and a `LAUNCHED` event appended in the same transaction. `None` when
    it is no longer queued."""
    run = repository.run(session, lab_id, run_id, lock=True)
    if run is None or run.phase != RunPhase.QUEUED:
        return None
    append(session, lab_id, run_id, launched(run_id, at_ms, next_seq(session, lab_id, run_id)))
    return run
