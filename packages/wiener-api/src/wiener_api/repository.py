"""Every query on a tenant-scoped table, and there are no others.

`docs/design/wiener.md` §7.1 names the cost of a tenant column plainly: **a filter you can
forget is a leak**, and it is the class of bug that stays invisible until it is a disclosure.
So the guard is not "remember the filter" — it is that a query lives here or it does not exist,
and every function here takes `lab_id` as its first parameter after the session.
`tests/test_tenancy.py` holds both halves. A177.

**Writes live here too**, though the scan only enforces reads. A row inserted with the wrong
`lab_id` is the same leak arriving a day later, and splitting reads from writes across two
files would mean two answers to *where does the database get touched*.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import Integer, case, delete, func, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.sql.functions import GenericFunction
from wiener_core.events import EventKind
from wiener_core.state import ENDED, RunPhase

from wiener_api.models import (
    RetentionSweep,
    Run,
    RunArtifact,
    RunEventRow,
    RunIntent,
    Runner,
    RunnerCheck,
    RunTask,
    SourceCheck,
    WienerSetting,
)
from wiener_api.task_query import TaskQuery


class _array_length(GenericFunction):
    """How many items a JSON array holds, `NULL` for anything that is not an array.

    **Two spellings because the column is two types**: `JSONB` in Postgres, whose
    `jsonb_array_length` raises on a scalar (a JSON `null` is what a Python `None` stores), and
    plain JSON in the SQLite the suite runs on, whose `json_array_length` answers 0 for one.
    """

    type = Integer()
    inherit_cache = True
    name = "wiener_array_length"


@compiles(_array_length)
def _sqlite_length(element, compiler, **kw):
    return f"json_array_length({compiler.process(element.clauses, **kw)})"


@compiles(_array_length, "postgresql")
def _postgres_length(element, compiler, **kw):
    arg = compiler.process(element.clauses, **kw)
    return f"CASE WHEN jsonb_typeof({arg}) = 'array' THEN jsonb_array_length({arg}) END"


def run(session: Session, lab_id: str, run_id: str, *, lock: bool = False) -> Run | None:
    """One run. `lock` holds its row until the transaction ends (`FOR UPDATE`), for a writer
    that reads the run and decides on what it read: a claim, a `seq`."""
    query = select(Run).where(Run.lab_id == lab_id, Run.id == run_id)
    return session.scalar(query.with_for_update() if lock else query)


def runs(session: Session, lab_id: str, limit: int = 50) -> list[Run]:
    return list(session.scalars(
        select(Run).where(Run.lab_id == lab_id).order_by(Run.submitted_at.desc()).limit(limit)
    ))


def runs_page(session: Session, lab_id: str, *, phase: str | None = None,
              who: str | None = None, executor: str | None = None,
              analysis: str | None = None, test: str | None = None,
              after: int = 0, limit: int = 25) -> tuple[list[Run], int]:
    """One page of the board, filtered — and **the total that matches the same filters**.

    A footer reading `1-7 of 49` while the filter says *failed only* would be counting a
    different question from the one the page answers, so both come from one `where`.
    """
    query = select(Run).where(Run.lab_id == lab_id)
    if phase:
        query = query.where(Run.phase == phase)
    if who:
        query = query.where(Run.submitted_by == who)
    if executor:
        query = query.where(Run.executor == executor)
    sender = analysis or test
    if sender:
        # **What sent it, asked of the server** (keys and one source): one analysis's or one
        # test's runs are few, and all of them, so a page joining a capped list never drops one.
        column = RunArtifact.analysis if analysis else RunArtifact.test
        query = query.join(RunArtifact, (RunArtifact.lab_id == Run.lab_id)
                           & (RunArtifact.id == Run.artifact_id)).where(column == sender)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    ordered = query.order_by(Run.submitted_at.desc(), Run.id)
    paged = ordered if sender else ordered.offset(after).limit(min(limit, 200))
    page = list(session.scalars(paged))
    return page, total


def latest_by_analysis(session: Session, lab_id: str, analyses: list[str]) -> dict[str, Run]:
    """Each named analysis's newest run, in one statement: what Home shows beside each row."""
    if not analyses:
        return {}
    rows = session.execute(
        select(RunArtifact.analysis, Run)
        .join(RunArtifact, (RunArtifact.lab_id == Run.lab_id) & (RunArtifact.id == Run.artifact_id))
        .where(Run.lab_id == lab_id, RunArtifact.analysis.in_(analyses))
        .order_by(RunArtifact.analysis, Run.submitted_at.desc(), Run.id.desc())
    )
    latest: dict[str, Run] = {}
    for analysis, run in rows:
        latest.setdefault(analysis, run)
    return latest


def task_counts(session: Session, lab_id: str, run_ids: list[str]) -> dict[str, tuple[int, int]]:
    """`{run_id: (done, seen)}` for a page of runs, in **one GROUP BY**.

    This is what `run_task` was built for. `Board.tsx` used to say progress could not be shown
    because it would mean folding every run's events on every page load — true before W2, when
    there was no projection to group over. There is one now, it is indexed on `run_id`, and
    this is an aggregate over one page rather than a fold over a history.

    **Tasks, not steps.** `steps_declared` lives in the artifact and reading one per row is the
    expensive thing the old comment was right about; how many tasks a run has SEEN is a column.
    """
    if not run_ids:
        return {}
    done = func.sum(case((RunTask.status.in_(("COMPLETED", "CACHED")), 1), else_=0))
    rows = session.execute(
        select(RunTask.run_id, done, func.count())
        .where(RunTask.lab_id == lab_id, RunTask.run_id.in_(run_ids))
        .group_by(RunTask.run_id)
    ).all()
    return {run_id: (int(finished or 0), int(seen or 0)) for run_id, finished, seen in rows}


def attempts_of(session: Session, lab_id: str, run_id: str) -> list[list]:
    """Every attempt this run recorded, as the projection stored them.

    **One column, not a fold.** `run_task.attempts` is written by the projection that writes the
    row, so the attempts are already here — replaying the event stream to rediscover them is the
    expensive shape A191 named. Ordered so the sweep's input is stable run to run, which is what
    keeps a chart from redrawing differently on a refresh.
    """
    rows = session.execute(
        select(RunTask.attempts)
        .where(RunTask.lab_id == lab_id, RunTask.run_id == run_id)
        .order_by(RunTask.task_id)
    ).all()
    return [row[0] for row in rows]


def task_windows(session: Session, lab_id: str, run_id: str) -> list[tuple[int, str, list]]:
    """`(task_id, process, attempts)` per task — everything the timeline needs, in one query.

    **A wider `attempts_of`, not a replacement for it.** The envelope needs only the attempts
    and says so; the timeline needs to know which lane each belongs to and which task a bar
    names, and adding two columns to the envelope's query would make it carry what it does not
    read.

    **One indexed `SELECT`, never a fold** — A191, and the same argument `attempts_of`'s
    docstring makes: the attempts are already a column because the projection wrote them when
    it wrote the row, so replaying a 5,000-task run's 15,000 events to rediscover them is the
    expensive shape that rule exists to name.

    Ordered by `task_id` so the sweep's input is stable run to run. `lanes()` sorts its own bars
    and is order-independent by test, but a stable query is what keeps *that* test honest rather
    than accidentally true.
    """
    rows = session.execute(
        select(RunTask.task_id, RunTask.process, RunTask.attempts)
        .where(RunTask.lab_id == lab_id, RunTask.run_id == run_id)
        .order_by(RunTask.task_id)
    ).all()
    return [(task_id, process, attempts or []) for task_id, process, attempts in rows]


def artifacts_of(session: Session, lab_id: str, artifact_ids: list[str]) -> dict[str, RunArtifact]:
    """`{artifact_id: artifact}` for a page of runs, in one statement rather than one per row:
    what sent each, its name and which pipeline it is (keys and one source, decision 1)."""
    if not artifact_ids:
        return {}
    rows = session.scalars(select(RunArtifact).where(
        RunArtifact.lab_id == lab_id, RunArtifact.id.in_(artifact_ids)))
    return {row.id: row for row in rows}


def durations_by_pipeline(session: Session, lab_id: str, *, days: int = 14,
                          floor: int = 3) -> dict[str, int]:
    """`{run_identity: median_ms}` over finished runs — what *vs usual* is measured against.

    **`GROUP BY` the pipeline, which the repository could not do** until `run_identity` was
    written. `rn-board` calls this the board's best number, and the reason is that a median in
    the abstract is trivia while the same median beside a run is a judgement.

    **Folded in Python, deliberately**, following `board_summary`'s stated argument rather than
    reopening it: a median has no portable SQL spelling across SQLite and Postgres, and the
    window is hundreds of runs.

    **A group below `floor` returns no median at all.** *Usually 38m* over two runs is not a
    usual — it is one number wearing the clothes of a distribution, and a page that showed it
    would invite a reader to treat noise as a baseline.
    """
    since = datetime.now(UTC) - timedelta(days=days)
    rows = session.execute(
        select(RunArtifact.run_identity, Run.submitted_at, Run.ended_at)
        .join(RunArtifact, RunArtifact.id == Run.artifact_id)
        .where(
            Run.lab_id == lab_id,
            Run.submitted_at >= since,
            Run.ended_at.isnot(None),
            RunArtifact.run_identity.isnot(None),
        )
    ).all()

    spans: dict[str, list[int]] = {}
    for digest, started, ended in rows:
        spans.setdefault(digest, []).append(int((ended - started).total_seconds() * 1000))

    return {
        digest: sorted(values)[len(values) // 2]
        for digest, values in spans.items()
        if len(values) >= floor
    }


def board_summary(session: Session, lab_id: str, *, days: int = 14) -> dict:
    """What the board's tiles and its fortnight of columns are counting.

    **Durations are folded in Python, deliberately.** A median and a p95 are the two numbers
    that say whether a run is behaving, and neither has a portable SQL spelling across SQLite
    and Postgres. The window is a fortnight of runs — hundreds, not millions — so pulling the
    finished ones back and sorting them is cheaper than a percentile expression that has to be
    written twice and tested on one.
    """
    since = datetime.now(UTC) - timedelta(days=days)
    window = select(Run).where(Run.lab_id == lab_id, Run.submitted_at >= since).subquery()

    by_phase = dict(session.execute(
        select(window.c.phase, func.count()).group_by(window.c.phase)
    ).all())

    # **Only runs that finished have a duration**, and an unfinished one is not a fast one.
    spans = sorted(
        int((ended - started).total_seconds() * 1000)
        for started, ended in session.execute(
            select(window.c.submitted_at, window.c.ended_at).where(window.c.ended_at.isnot(None))
        ).all()
    )

    def at(fraction: float) -> int | None:
        if not spans:
            return None
        return spans[min(len(spans) - 1, int(len(spans) * fraction))]

    # One bucket per day, oldest first, **including the days nothing ran** — a gap the chart
    # skipped would compress a quiet week into a busy-looking one.
    start = (datetime.now(UTC) - timedelta(days=days - 1)).date()
    buckets = {start + timedelta(days=n): {"succeeded": 0, "failed": 0} for n in range(days)}
    for submitted, phase in session.execute(
        select(window.c.submitted_at, window.c.phase)
    ).all():
        day = submitted.date()
        if day in buckets and phase in (RunPhase.SUCCEEDED, RunPhase.FAILED):
            buckets[day][phase] += 1

    return {
        "window_days": days,
        "failed": by_phase.get("failed", 0),
        "running": by_phase.get("running", 0),
        "succeeded": by_phase.get("succeeded", 0),
        "total": sum(by_phase.values()),
        "median_ms": at(0.5),
        "p95_ms": at(0.95),
        "days": [{"day": day.isoformat(), **counts} for day, counts in sorted(buckets.items())],
    }


def unfinished(session: Session, lab_id: str) -> list[Run]:
    """Runs that have not reached a terminal phase — what the heartbeat timer walks."""
    return list(session.scalars(
        select(Run).where(Run.lab_id == lab_id,
                          Run.phase.notin_([p.value for p in ENDED]))
    ))


def delete_run(session: Session, lab_id: str, run_id: str) -> int:
    """A run's rows, children first (Part H). Permanent: `run_intent` is its audit, and the
    person asked for the run to go."""
    removed = 0
    for model in (RunEventRow, RunTask, RunIntent):
        removed += session.execute(delete(model).where(
            model.lab_id == lab_id, model.run_id == run_id)).rowcount
    removed += session.execute(delete(Run).where(Run.lab_id == lab_id, Run.id == run_id)).rowcount
    return removed


def artifact_in_use(session: Session, lab_id: str, artifact_id: str) -> bool:
    """Whether any run still names this pipeline: it is kept while one does."""
    return session.scalar(select(func.count()).select_from(Run).where(
        Run.lab_id == lab_id, Run.artifact_id == artifact_id)) > 0


def delete_artifact(session: Session, lab_id: str, artifact_id: str) -> None:
    session.execute(delete(RunArtifact).where(RunArtifact.lab_id == lab_id,
                                              RunArtifact.id == artifact_id))


def next_claimable(session: Session, lab_id: str, full: set[str]) -> Run | None:
    """**The run table is the queue** (spec 2026-12-31, Galaxy's `db-skip-locked`): the oldest
    run still `queued` on a place with room, its row locked. `SKIP LOCKED` passes over a row
    another worker is claiming, so two workers never wait on, or take, the same run."""
    return session.scalar(
        select(Run)
        .where(Run.lab_id == lab_id, Run.phase == RunPhase.QUEUED, Run.runner.notin_(full))
        .order_by(Run.submitted_at, Run.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )


def launched_at(session: Session, lab_id: str, run_id: str) -> int | None:
    """When the run was last claimed to launch (its `LAUNCHED` event), in ms."""
    return session.scalar(select(func.max(RunEventRow.at_ms)).where(
        RunEventRow.lab_id == lab_id, RunEventRow.run_id == run_id,
        RunEventRow.kind == EventKind.LAUNCHED))


def going_by_place(session: Session, lab_id: str) -> dict[str, int]:
    """How many runs each place is launching or running now: what its limit is counted against."""
    rows = session.execute(
        select(Run.runner, func.count())
        .where(Run.lab_id == lab_id, Run.phase.in_([RunPhase.LAUNCHING, RunPhase.RUNNING]))
        .group_by(Run.runner)
    )
    return {runner: count for runner, count in rows}


def artifact(session: Session, lab_id: str, artifact_id: str) -> RunArtifact | None:
    return session.scalar(
        select(RunArtifact).where(RunArtifact.lab_id == lab_id, RunArtifact.id == artifact_id)
    )


def events(session: Session, lab_id: str, run_id: str,
           kind: EventKind | None = None, *, after: int | None = None,
           limit: int | None = None) -> list[RunEventRow]:
    """The record, in order. Everything else about a run is derivable from this. `kind` reads
    one kind of event only, and `after` and `limit` one page (#567), in the query rather than
    after it: the `(run_id, seq)` key orders and bounds it."""
    query = select(RunEventRow).where(RunEventRow.lab_id == lab_id, RunEventRow.run_id == run_id)
    if kind is not None:
        query = query.where(RunEventRow.kind == kind)
    if after is not None:
        query = query.where(RunEventRow.seq > after)
    query = query.order_by(RunEventRow.seq)
    if limit is not None:
        query = query.limit(limit)
    return list(session.scalars(query))


def tasks(session: Session, lab_id: str, run_id: str) -> list[RunTask]:
    """Every task of one run, in one query: what `projection.restored` rebuilds from."""
    return list(session.scalars(
        select(RunTask).where(RunTask.lab_id == lab_id, RunTask.run_id == run_id)
        .order_by(RunTask.task_id)
    ))


def task_statuses(session: Session, lab_id: str, run_id: str) -> dict[str, int]:
    """How many of a run's tasks are in each status, counted in SQL: what ingest needs of the
    tasks it does not touch (#566), without loading them."""
    return {status: n for status, n in session.execute(
        select(RunTask.status, func.count())
        .where(RunTask.lab_id == lab_id, RunTask.run_id == run_id)
        .group_by(RunTask.status)
    )}


def task(session: Session, lab_id: str, run_id: str, task_id: int) -> RunTask | None:
    return session.scalar(
        select(RunTask).where(
            RunTask.lab_id == lab_id, RunTask.run_id == run_id, RunTask.task_id == task_id
        )
    )


SORTS = {
    "-peak_rss_bytes": RunTask.peak_rss_bytes.desc().nullslast(),
    "peak_rss_bytes": RunTask.peak_rss_bytes.asc().nullsfirst(),
    "-realtime_ms": RunTask.realtime_ms.desc().nullslast(),
    "realtime_ms": RunTask.realtime_ms.asc().nullsfirst(),
    "task_id": RunTask.task_id.asc(),
}
"""A closed vocabulary, and a client-supplied column name is refused rather than interpolated.

**Nulls sort last on a descending sort**: absence is not a small number. A task that reported
no memory is not the task that used the least, and putting it at the bottom of *biggest first*
is the only reading that is not a claim.
"""


def _tasks_query(lab_id: str, run_id: str, filters: TaskQuery):
    query = select(RunTask).where(RunTask.lab_id == lab_id, RunTask.run_id == run_id)
    if filters.process:
        query = query.where(RunTask.process == filters.process)
    if filters.tag:
        # **Equality, never a prefix or a LIKE.** `RunTask.tag` is unindexed on purpose
        # (A200), and the bound that makes that safe is `run_id` above it: this scans one
        # run's tasks. A pattern match would invite the cross-run search the column was
        # deliberately shaped to refuse, and answers a question nobody on this screen asked.
        query = query.where(RunTask.tag == filters.tag)
    if filters.status:
        query = query.where(RunTask.status == filters.status)
    if filters.retried_only:
        query = query.where(_array_length(RunTask.attempts) > 1)
    if filters.attempt:
        # **This mirrors `TaskOut`'s `len(row.attempts or []) or 1` in SQL, exactly**, and
        # every piece is load-bearing. A task with no recorded attempt still had one:
        # `attempts` can be SQL NULL, the JSON value `null` (what SQLAlchemy stores for a
        # Python `None` in a JSON column) or `[]`, and `json_array_length` answers NULL, 0
        # and 0 to those three. A bare `= 1` therefore drops exactly the tasks *attempt 1*
        # asks for — silently, because an empty table looks like a filter that matched
        # nothing. `nullif(..., 0)` folds the two zeroes into NULL; the coalesce makes all
        # three 1.
        tries = func.coalesce(func.nullif(_array_length(RunTask.attempts), 0), 1)
        query = query.where(tries >= 3 if filters.attempt >= 3 else tries == filters.attempt)
    return query


DEFAULT_TASK_QUERY = TaskQuery()


def tasks_page(session: Session, lab_id: str, run_id: str,
               filters: TaskQuery = DEFAULT_TASK_QUERY) -> list[RunTask]:
    """One page of a run's tasks — filtered, sorted and paged in SQL.

    **A191.** `attempts` is a JSON blob, so ordering by peak memory across a 5,000-task run
    would mean loading 5,000 documents. The projection writes the three numbers into columns
    as it goes, so this is an `ORDER BY` over an index.

    `RunTask.task_id` is appended to every sort, because a page boundary needs a total order:
    two tasks with the same peak would otherwise be free to swap between page 1 and page 2.
    """
    query = (_tasks_query(lab_id, run_id, filters)
             .order_by(SORTS[filters.sort], RunTask.task_id)
             .offset(filters.after).limit(filters.limit))
    return list(session.scalars(query))


def tasks_total(session: Session, lab_id: str, run_id: str,
                filters: TaskQuery = DEFAULT_TASK_QUERY) -> int:
    """How many the same filters match. A table that says *404 more* has to know."""
    query = _tasks_query(lab_id, run_id, filters)
    return session.scalar(
        select(func.count()).select_from(query.subquery())
    ) or 0


def add(session: Session, lab_id: str, row) -> None:
    """Insert, with the laboratory stamped here rather than at the call site."""
    row.lab_id = lab_id
    session.add(row)


HERE = "local"
"""This computer's place: always there, set up by nobody."""


def runner(session: Session, lab_id: str, name: str, *, lock: str | None = None) -> Runner | None:
    """A place, removed or not. `lock="share"` holds it while a run is sent to it, so a removal
    waits; `lock="update"` is the removal's own lock, so a run sent meanwhile waits."""
    query = select(Runner).where(Runner.lab_id == lab_id, Runner.name == name)
    if lock:
        query = query.with_for_update(read=lock == "share")
    return session.scalar(query)


def places(session: Session, lab_id: str) -> list[Runner]:
    """Every place this lab has had, this computer first, then by name."""
    rows = session.scalars(select(Runner).where(Runner.lab_id == lab_id).order_by(Runner.name))
    return sorted(rows, key=lambda r: r.name != HERE)


def here(session: Session, lab_id: str, by: str = "wiener") -> Runner:
    """This computer's row, made the first time it is asked for."""
    row = runner(session, lab_id, HERE)
    if row is None:
        row = Runner(lab_id=lab_id, name=HERE, record={"name": HERE, "kind": HERE},
                     updated_at=datetime.now(UTC), updated_by=by)
        session.add(row)
        session.flush()
    return row


def put_places(session: Session, lab_id: str, records: list[dict], by: str) -> list[str]:
    """Settings' whole list of places, as rows: a new name is added (or restored, if it was
    removed), a listed one takes its new record, an unlisted one is removed. **A place with runs
    waiting or going is not removed**: its name and count come back, and nothing is changed."""
    here(session, lab_id, by)
    now = datetime.now(UTC)
    listed = {str(r["name"]): r for r in records}
    rows = {r.name: r for r in places(session, lab_id) if r.name != HERE}
    gone = [name for name, row in rows.items() if row.removed_at is None and name not in listed]
    # **Locked before its runs are counted**: a run being sent holds its place, so the count
    # waits for it and sees it. Counted first, a removal could pass and then remove the place
    # under the run that had just been sent.
    for name in gone:
        runner(session, lab_id, name, lock="update")
    going = [r.runner for r in unfinished(session, lab_id)]
    blocked = [f"{name} has {going.count(name)} {'run' if going.count(name) == 1 else 'runs'}"
               for name in gone if name in going]
    if blocked:
        return blocked
    for name in gone:
        rows[name].removed_at, rows[name].updated_at, rows[name].updated_by = now, now, by
    for name, record in listed.items():
        row = rows.get(name)
        if row is None:
            session.add(Runner(lab_id=lab_id, name=name, record=record, updated_at=now,
                               updated_by=by))
        else:
            row.record, row.removed_at, row.updated_at, row.updated_by = record, None, now, by
    return []


def setting_values(session: Session, lab_id: str) -> dict[str, object]:
    """This lab's stored settings, by key."""
    rows = session.execute(select(WienerSetting.key, WienerSetting.value)
                           .where(WienerSetting.lab_id == lab_id))
    return {key: value for key, value in rows}


def put_setting(session: Session, lab_id: str, key: str, value: object, by: str) -> None:
    """One setting's value, inserted or replaced. Read, then written: fine for a menu a person
    clicks, and the same on the suite's SQLite as on Postgres."""
    row = session.get(WienerSetting, (lab_id, key))
    if row is None:
        session.add(WienerSetting(lab_id=lab_id, key=key, value=value,
                                  updated_at=datetime.now(UTC), updated_by=by))
    else:
        row.value, row.updated_at, row.updated_by = value, datetime.now(UTC), by


def finished_before(session: Session, lab_id: str, phases: set[str], before: datetime,
                    *, uncleared: bool = False) -> list[Run]:
    """Runs in `phases` that ended at or before `before`, oldest first: what a retention limit
    reaches. `uncleared` keeps only those whose working files are still there."""
    query = select(Run).where(Run.lab_id == lab_id, Run.phase.in_(sorted(phases)),
                              Run.ended_at.is_not(None), Run.ended_at <= before)
    if uncleared:
        query = query.where(Run.work_cleared_at.is_(None))
    return list(session.scalars(query.order_by(Run.ended_at)))


def record_sweep(session: Session, lab_id: str, ran_at: datetime, removed: dict[str, int]) -> None:
    for category, count in removed.items():
        session.add(RetentionSweep(lab_id=lab_id, ran_at=ran_at, category=category,
                                   removed=count))


def last_sweep(session: Session, lab_id: str) -> tuple[datetime, dict[str, int]] | None:
    ran_at = session.scalar(select(func.max(RetentionSweep.ran_at))
                            .where(RetentionSweep.lab_id == lab_id))
    if ran_at is None:
        return None
    rows = session.execute(select(RetentionSweep.category, RetentionSweep.removed).where(
        RetentionSweep.lab_id == lab_id, RetentionSweep.ran_at == ran_at)).all()
    return ran_at, dict(rows)


Check = type[RunnerCheck] | type[SourceCheck]


def record_check(session: Session, lab_id: str, kind: Check, name: str, at: datetime,
                 problems: list[str]) -> None:
    """A place's or a source's latest check, in its own kind's table, replacing the one before."""
    if kind is RunnerCheck and name == HERE:
        here(session, lab_id)
    row = session.get(kind, (lab_id, name))
    if row is None:
        session.add(kind(lab_id=lab_id, name=name, checked_at=at, problems=problems))
    else:
        row.checked_at, row.problems = at, problems


def checks(session: Session, lab_id: str, kind: Check) -> dict[str, tuple[datetime, list[str]]]:
    """Each place's or each source's latest check, by name."""
    rows = session.scalars(select(kind).where(kind.lab_id == lab_id)).all()
    return {r.name: (r.checked_at, list(r.problems or [])) for r in rows}
