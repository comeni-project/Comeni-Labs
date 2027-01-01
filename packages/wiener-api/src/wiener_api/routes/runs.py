"""The public surface: upload an artifact, submit a run, read what happened.

Every body here is `extra="forbid"`, which is what makes an unexpected field a 422 rather than
a field silently ignored — and the field somebody would try is a path.
"""

import mimetypes
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from comeni_core.data.dataset import Dataset
from comeni_core.data.params import Staged
from comeni_core.diagnostics import coded
from comeni_core.zipstream import stream as zip_stream
from fastapi import (
    APIRouter,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from wiener_core.events import EventKind, RunEvent, TaskStatus
from wiener_core.measured import DecidedValue, MeasuredView
from wiener_core.series import Series, series
from wiener_core.signals import signal_of
from wiener_core.state import ENDED, Attempt, RunPhase
from wiener_core.timeline import Timeline, lanes

from wiener_api import db, jobs, repository
from wiener_api.models import Run, RunArtifact, SentBy
from wiener_api.outputs import kind_of_file
from wiener_api.runners.home import Homecoming
from wiener_api.services import (
    admission,
    artifacts,
    control,
    deletion,
    launcher,
    results_zip,
    stream,
    verbs,
)
from wiener_api.services.artifacts import (
    admit,
    declared_holes,
    input_facts,
    input_shape,
    input_tables,
    optional_columns,
    optional_holes,
    run_rules,
)
from wiener_api.services.manifest import Manifest
from wiener_api.services.projection import restored
from wiener_api.settings import settings
from wiener_api.task_query import TaskQuery

router = APIRouter(prefix="/api")


class SubmitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    artifact_id: str
    params: dict[str, str | list[str] | list[dict[str, str]] | Staged] = {}
    """The values only the laboratory can supply, and **the artifact is the schema**.

    Mendel emits every value it can justify and `= null` for every value it cannot, so a
    submission fills precisely those nulls — no more, and no fewer. That makes this map
    flexible without being open: `declared_holes()` reads them out of the artifact, so an
    unknown key and a missing one are both refused, for any pipeline, including one Mendel
    never built.

    **Not stored in a table** — invariant 15 (`docs/design/invariants.md`). They are written to
    the run's own `params.json` at submit, so a lost job loses a delay rather than the run, and
    deleting the run deletes them (#273).

    **A value may be a list of rows**, which is a samplesheet composed in the browser: the
    launcher writes it as a CSV into the run's workdir and points the parameter at that file.
    A plain string is passed through unchanged, so a laboratory that already has a samplesheet
    still gives its path — the table editor is a convenience over that, not a gate in front of
    it.
    """
    data: Dataset | None = None
    """The dataset these parameters name, as it was measured: what each sample and file is, and the
    stamp that says a file has not changed. Kept with the run (`manifest.json`), never in a table.
    Absent from a run sent by hand."""
    executor: Literal["local"] = "local"
    """Kept for clients that send it; where a run executes is `runner` now (#618)."""
    runner: str = Field(default="local", pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")
    """Where it runs: `local`, or a runner configured in Settings → Running (`GET /runners`).
    Anything else is refused (`MW0104`)."""


class RunRuleView(BaseModel):
    """A constraint only a run can settle (#460): when every param in `given` is supplied, those
    in `requires` must be and those in `forbids` must not. `says` is the sentence to show."""

    given: list[str]
    requires: list[str] = []
    forbids: list[str] = []
    says: str


class ArtifactStored(BaseModel):
    artifact_id: str
    digest: str
    size_bytes: int
    declared: list[str] = []
    """The parameters this artifact leaves `null` — what a submission must fill, exactly.

    **Returned here so nobody has to provoke a 422 to find out.** `submit` already refuses with
    `declared`/`missing`/`unknown`, and a client could learn the shape by posting an empty map
    and reading the refusal — which works, and would make an error the documented way to ask a
    question. The moment somebody has uploaded an artifact is the moment they need to know what
    it wants, so it is said then.
    """

    optional: list[str] = []
    """The declared parameters a run may leave empty (#460); send `""` for one left empty."""
    rules: list[RunRuleView] = []
    """What a run's values must satisfy between optional inputs, checked before sending."""

    input_form: Literal["direct", "samplesheet"] = "direct"
    """Whether `params.input` is a glob or the path to a samplesheet.

    **The one hole whose name does not say what it wants.** `params.gtf` and `params.gtf_2` are
    two nulls and the run sheet asks for two files with no help from anybody — two same-type
    channels work here by construction. `params.input` is **one null either way**, so without
    this the form asks the same question for a glob and a CSV, somebody answers with the wrong
    kind of thing, and the run fails inside Nextflow minutes later.
    """

    input_optional_columns: list[str] = []
    """The file columns a row may leave blank: a single-end sample's second reads (#466)."""
    input_facts: list["FactColumnView"] = []
    """The samplesheet's fact columns (#466), each checked when the run starts as here."""

    input_tables: list["TableInputView"] = []
    """Study inputs supplied as tables of several items, such as databases (#466): each asked
    for as a table of its own, under its param."""

    input_columns: list[str] = []
    """The samplesheet's columns, when `input_form` is `samplesheet`. Empty otherwise.

    `sample` is not among them and never will be: it is the identifier column every row
    carries, and it is the browser's to render. These are the *file* columns each sample
    supplies — `reads_1`, `reads_2`, `gtf`."""


class TableInputView(BaseModel):
    """A study input supplied as a table of several items (#466)."""

    param: str
    name: str
    """What its rows are called on each sample, such as `database`."""
    columns: list[str]
    """The file columns, after `name`, which every row carries."""
    facts: list[str] = []
    """The item facts a step selects on, after the files; a row may leave one blank."""


class FactColumnView(BaseModel):
    """A samplesheet column each row states a fact in (#466)."""

    column: str
    kind: Literal["boolean", "enum", "integer", "number", "key", "sample_ref"]
    values: list[str] = []
    minimum: float | None = None
    maximum: float | None = None
    required: bool
    """A blank cell stops the run."""
    auto: bool = False
    """A blank cell, or `auto`, is measured in the run."""
    why: str


class RunAccepted(BaseModel):
    run_id: str


class EventPage(BaseModel):
    """A page of the record, **and where to subscribe from when you have read it**.

    The handoff is the only ordering subtlety in the console (§7.2), so it is a field rather
    than a convention: page from Postgres, then tail from `stream_id`. A browser that has been
    closed for a day does not scroll back through Redis.
    """

    events: list[dict]
    cursor: int
    """The highest `seq` on this page. `-1` when the run has no events yet."""
    stream_id: str
    """The Redis id to resume after. `"0-0"` when the tail is empty or has been trimmed."""


class RunRow(BaseModel):
    id: str
    phase: str
    executor: str
    runner: str = "local"
    """Which runner launched it (#618): `local`, or a name from Settings → Running."""
    name: str = ""
    """What a person called the pipeline this run is of — Plan 6 phase 2.

    `""` for an artifact uploaded without one, which every artifact predating this field is and
    every hand-uploaded `mendel build` artifact still may be. The row draws `run <id>` then,
    which is what it drew before the field existed. **Never derived from the digest**: a name
    nobody chose is worse than no name, because a reader cannot tell the two apart.
    """
    submitted_by: str
    submitted_at: datetime
    ended_at: datetime | None = None
    """So the board can say how long a run took without opening it."""
    tasks_done: int = 0
    tasks_seen: int = 0
    """**Tasks, not steps.** `steps_declared` is in the artifact and reading one per row is
    what the board could never afford; how many tasks a run has seen is one GROUP BY over the
    `run_task` projection W2 built."""
    sent_by: SentBy = SentBy.HAND
    """What sent it (keys and one source, decision 1)."""
    analysis: str | None = None
    """The analysis that sent it, exactly when `sent_by` is `analysis`: **the one key** from a run
    to its analysis (#536). Ask `?analysis=` for an analysis's runs rather than filtering a page."""
    test: str | None = None
    """The registered test that sent it, exactly when `sent_by` is `registry`."""
    run_identity: str | None = None
    """Which pipeline this run is of: Mendel reports the same value for every kept pipeline,
    computed the same way, so a page can say whether an analysis's kept file is the one this run
    ran. **Not a join key**: two analyses kept from one pipeline share it; `analysis` is the key.
    `None` for an artifact uploaded before this was recorded."""


class RunsPage(BaseModel):
    """A page of the board, and the total the same filters match."""

    runs: list[RunRow]
    total: int


class DayCount(BaseModel):
    day: str
    succeeded: int
    failed: int


class BoardSummary(BaseModel):
    """What the tiles count. **Every field is a tally or a percentile over `run`** — nothing
    here folds an event stream, which is what keeps the board a page and not a job."""

    window_days: int
    failed: int
    running: int
    succeeded: int
    total: int
    median_ms: int | None
    p95_ms: int | None
    days: list[DayCount]
    by_pipeline: dict[str, int] = {}
    """`{run_identity: median_ms}` — what *vs usual* is measured against.

    **A median in the abstract is trivia; the same median beside a run is a judgement.** That is
    `rn-board`'s argument for why this is the board's best number and why it only earned a place
    by moving onto a row.

    A pipeline with fewer than a floor of finished runs is **absent**, not zero: *usually 38m*
    over two runs is one number wearing the clothes of a distribution.

    **A delta needs a finished run.** `-43% vs usual` under a live bar reads as *it was faster*,
    which is the opposite of what it means — a running row says `of ~38m` instead. That rule is
    the page's to keep; this field only supplies the number.
    """


ANALYSIS_ID = r"^[A-Za-z0-9_-]{1,64}$"
"""An analysis is an id (a Mendel draft's), never text or a path, and never empty (#536)."""
TEST_ID = r"^[A-Za-z0-9_.:-]{1,128}$"
"""A registered test's fingerprint."""


@router.post("/artifacts", status_code=201, operation_id="uploadArtifact",
             summary="Upload a gated pipeline directory")
async def upload_artifact(
    bundle: UploadFile,
    name: Annotated[str, Form()] = "",
    sent_by: Annotated[SentBy, Form()] = SentBy.HAND,
    analysis: Annotated[str | None, Form(pattern=ANALYSIS_ID)] = None,
    test: Annotated[str | None, Form(pattern=TEST_ID)] = None,
) -> ArtifactStored:
    """**`name` is optional and stays optional.** The browser is the courier and it has the
    draft's name to send; `curl -F bundle=@run.zip` has nothing to send and must keep working,
    because an air-gapped site uploading a `mendel build` artifact by hand is invariant 13's
    customer rather than a degraded one. An artifact with no name reads `run <id>`.

    **What sent it** (keys and one source): an analysis names itself, a registry test its
    fingerprint, exactly then; a hand upload names nothing. Half of one, or two at once, is
    refused here, before the database's own check would.
    """
    if (sent_by is SentBy.ANALYSIS) != (analysis is not None) \
            or (sent_by is SentBy.REGISTRY) != (test is not None):
        raise HTTPException(status_code=422, detail=(
            "An upload names an analysis exactly when sent by one, and a test exactly when sent "
            "by a registry test."))
    try:
        artifact_id, digest, size, runs_as = admit(await bundle.read())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    with db.session_scope() as session:
        repository.add(session, settings.lab_id, RunArtifact(
            id=artifact_id, uploaded_by="operator", uploaded_at=datetime.now(UTC),
            digest=digest, size_bytes=size, name=name.strip()[:200],
            sent_by=sent_by, analysis=analysis, test=test,
            # **The column stopped being decoration here.** Declared in W1 and never assigned;
            # it is the key that lets the browser put runs beside pipelines without either
            # server learning the other exists.
            run_identity=runs_as,
        ))
    form, columns = input_shape(artifact_id)
    facts = [FactColumnView(**f) for f in input_facts(artifact_id)]
    blank = optional_columns(artifact_id)
    holes = declared_holes(artifact_id)
    return ArtifactStored(artifact_id=artifact_id, digest=digest, size_bytes=size,
                          declared=sorted(holes),
                          optional=sorted(optional_holes(artifact_id) & holes),
                          rules=[RunRuleView(**r) for r in run_rules(artifact_id)],
                          input_form=form, input_columns=columns, input_facts=facts,
                          input_optional_columns=blank,
                          input_tables=[TableInputView(**t) for t in input_tables(artifact_id)])


@router.post("/runs", status_code=202, operation_id="submitRun", summary="Run a pipeline")
async def submit(body: SubmitRequest) -> RunAccepted:
    run_id = secrets.token_hex(16)
    from wiener_api import runners

    chosen = runners.of_installation().runners.get(body.runner)
    if chosen is None:
        raise HTTPException(status_code=422, detail=coded(
            "MW0104", f"there is no runner {body.runner!r} on this installation"))
    with db.session_scope() as session:
        if repository.artifact(session, settings.lab_id, body.artifact_id) is None:
            raise HTTPException(status_code=404, detail="no such artifact")
        # **Its place, held while it is sent** (keys and one source, decision 2): a removal waits
        # for this transaction, and one that came first leaves the place removed, refused here.
        if chosen.name == repository.HERE:
            repository.here(session, settings.lab_id)
        place = repository.runner(session, settings.lab_id, chosen.name, lock="share")
        if place is None or place.removed_at is not None:
            raise HTTPException(status_code=422, detail=coded(
                "MW0104", f"there is no runner {body.runner!r} on this installation"))

        given = {k: v.model_dump() if isinstance(v, Staged) else v
                 for k, v in body.params.items()}
        refused = admission.admit(admission.AdmissionRequest.of(
            given, artifact_id=body.artifact_id, runner=chosen,
            described=body.data.files if body.data is not None else None))
        if refused:
            first = refused[0]
            raise HTTPException(status_code=422, detail=first.detail
                                if isinstance(first.detail, dict) else first.says())
        repository.add(session, settings.lab_id, Run(
            id=run_id, artifact_id=body.artifact_id, submitted_by="operator",
            submitted_at=datetime.now(UTC), phase="queued", executor=chosen.kind,
            runner=chosen.name,
            ingest_secret=secrets.token_hex(16),
        ))
        # **Written before the row commits** (#273): a run never exists without its
        # parameters, and they live in its own directory rather than in the job, so a Redis
        # that loses the job loses a delay, not the run.
        try:
            launcher.write_params(run_id, {k: v.model_dump() if isinstance(v, Staged) else v
                                           for k, v in body.params.items()})
            if body.data is not None:
                Manifest(data=body.data).write(launcher.work_dir(run_id))
        except OSError as exc:
            raise HTTPException(status_code=507, detail=coded(
                "MW0101", f"the run's parameters could not be written: {exc.strerror}",
            )) from exc
    # **The row is the queue** (spec 2026-12-31): a worker claims it from the run table, so
    # nothing is sent to Redis and nothing can leave the run waiting if Redis refuses.
    return RunAccepted(run_id=run_id)


@router.delete("/runs/{run_id}", status_code=204, operation_id="deleteRun",
               summary="Delete a finished run, its files and its record, permanently")
def delete_run(run_id: str) -> None:
    """**Permanent**, and only for a finished run: a live one is refused with what to do first.
    Its pipeline goes too when no other run uses it (Part H)."""
    try:
        deletion.delete_run(run_id)
    except LookupError:
        raise HTTPException(status_code=404, detail="no such run") from None
    except deletion.Refused as refused:
        raise HTTPException(status_code=409, detail=str(refused)) from None


@router.get("/runs", operation_id="listRuns", summary="The board")
def board(phase: RunPhase | None = None, who: str | None = None, executor: str | None = None,
          analysis: Annotated[str | None, Query(pattern=ANALYSIS_ID)] = None,
          test: Annotated[str | None, Query(pattern=TEST_ID)] = None,
          after: int = 0, limit: int = 25) -> RunsPage:
    """One page of runs, newest first, with each row's task tally beside it. `analysis` or `test`
    gives all of that analysis's or test's runs, unpaged: the key asked of the server."""
    with db.session_scope() as session:
        page, total = repository.runs_page(session, settings.lab_id, phase=phase, who=who,
                                           executor=executor, analysis=analysis, test=test,
                                           after=after, limit=limit)
        return RunsPage(runs=_rows(session, page),
                        total=total)


def _rows(session, page: list) -> list[RunRow]:
    """Board rows for runs, each with its task tally and what its upload says, in one statement
    per kind rather than one per row."""
    counts = repository.task_counts(session, settings.lab_id, [r.id for r in page])
    artifacts = repository.artifacts_of(session, settings.lab_id, [r.artifact_id for r in page])

    def row(r) -> RunRow:
        art = artifacts.get(r.artifact_id)
        return RunRow(id=r.id, phase=r.phase, executor=r.executor, runner=r.runner,
                      submitted_by=r.submitted_by, submitted_at=r.submitted_at,
                      ended_at=r.ended_at,
                      tasks_done=counts.get(r.id, (0, 0))[0],
                      tasks_seen=counts.get(r.id, (0, 0))[1],
                      run_identity=art.run_identity if art else None,
                      name=art.name if art else "",
                      sent_by=art.sent_by if art else SentBy.HAND,
                      analysis=art.analysis if art else None,
                      test=art.test if art else None)

    return [row(r) for r in page]


class LatestRuns(BaseModel):
    latest: dict[str, RunRow]
    """Each analysis asked for that has a run, by its id, with its newest run."""


@router.get("/runs/latest", operation_id="readLatestRuns",
            summary="Each analysis's newest run")
def latest_runs(analyses: str = "") -> LatestRuns:
    """`?analyses=a,b,c`: what Home shows beside each analysis, in one call. **Declared before
    `/runs/{run_id}`**, as `summary` is, or `latest` would be taken for a run id."""
    asked = [a for a in analyses.split(",") if a][:500]
    with db.session_scope() as session:
        latest = repository.latest_by_analysis(session, settings.lab_id, asked)
        rows = dict(zip(latest, _rows(session, list(latest.values())), strict=True))
    return LatestRuns(latest=rows)


@router.get("/runs/summary", operation_id="readBoardSummary",
            summary="What the board's tiles count")
def board_summary(days: int = 14) -> BoardSummary:
    """**Declared before `/runs/{run_id}`**, or FastAPI matches `summary` as a run id and every
    request 404s on a run nobody asked for. A literal path and a parameterised one that can
    both match are ordered, never disambiguated."""
    with db.session_scope() as session:
        window = max(1, min(days, 90))
        return BoardSummary(
            **repository.board_summary(session, settings.lab_id, days=window),
            by_pipeline=repository.durations_by_pipeline(session, settings.lab_id, days=window),
        )


def _tag(row, *more) -> str:
    """What a polled view of a run is a function of (#593): its record's last event, its phase
    and when it ended, and anything else the view names. The page polls `/runs/{id}`, `/graph`
    and `/overview` every 4 s; an answer the browser already holds is a 304, with nothing
    restored or laid out again. A browser revalidates with `If-None-Match` on its own."""
    ended = row.ended_at.isoformat() if row.ended_at else ""
    return '"' + "-".join(str(part) for part in (row.last_seq, row.phase, ended, *more)) + '"'


def _unchanged(request: Request, response: Response, tag: str) -> Response | None:
    response.headers["ETag"] = tag
    response.headers["Cache-Control"] = "no-cache"
    if request.headers.get("if-none-match") == tag:
        return Response(status_code=304, headers={"ETag": tag, "Cache-Control": "no-cache"})
    return None


@router.get("/runs/{run_id}", operation_id="readRun", summary="A run, projected")
def read(run_id: str, request: Request, response: Response) -> dict:
    with db.session_scope() as session:
        row = repository.run(session, settings.lab_id, run_id)
        if row is None:
            raise HTTPException(status_code=404)
        held = _unchanged(request, response, _tag(row, row.executor, row.work_cleared_at))
        if held is not None:
            return held
        state = restored(session, settings.lab_id, run_id).model_dump(mode="json")
        # **Beside the projection, never inside it.** `RunState` is what `wiener-core` folded
        # from the events, and a name is not in the events — it came off the upload. Folding it
        # in would put a field on the pure type that no event can produce, which is how a
        # projection stops being replayable from its own record.
        art = repository.artifact(session, settings.lab_id, row.artifact_id)
        state["name"] = art.name if art else ""
        # What sent it (keys and one source): `/runs/:id` opens a run under its analysis by this.
        state["sent_by"] = art.sent_by if art else SentBy.HAND.value
        state["analysis"] = art.analysis if art else None
        # **Where the run went, beside how long it took.** The artboard's header reads
        # `local · started 21:04`, and the executor was on the board's rows and nowhere on the
        # run itself — so the page that shows one run could not say where it ran.
        state["executor"] = row.executor
        # Which runner (#618): `local`, or a name from Settings → Running, for *Ran on Lab HPC*.
        state["runner"] = row.runner
        # Part H: retention deleted its working files; results and record stay.
        state["work_cleared"] = row.work_cleared_at is not None
        # Why it ended before Nextflow could say (audit 2, D8).
        state["stopped"] = launcher.stopped_because(run_id)
    return state


class MeasuredOut(BaseModel):
    """What the run measured, beside what the pipeline was built on (#465, #217)."""

    facts: list[MeasuredView]
    decided: list[DecidedValue]


@router.get("/runs/{run_id}/measured", operation_id="readRunMeasured",
            summary="What the run measured, confirmed or disagreeing")
def run_measured(run_id: str) -> MeasuredOut:
    """Each fact a measuring step reported, compared with the estimate the build used, and
    each value a run-time setting took. Empty for a run that measured nothing or has not
    finished: facts are read when it completes."""
    from wiener_core.measured import Estimate, collect, compare

    from wiener_api.services.projection import _artifact_pipeline

    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
        found = collect(RunEvent.model_validate(row.payload) for row in
                        repository.events(session, settings.lab_id, run_id,
                                          kind=EventKind.MEASURED))
        pipeline = _artifact_pipeline(session, settings.lab_id, run_id)
    estimates = [Estimate(measurement=c.measurement, estimate=c.estimate, used_by=c.used_by)
                 for c in (pipeline.confirms if pipeline is not None else [])]
    return MeasuredOut(facts=compare(found, estimates), decided=found.decided)


@router.get("/runs/{run_id}/events", operation_id="readRunEvents",
            summary="The record, in order")
def events(run_id: str, after: int = -1, limit: int = 200) -> EventPage:
    """What the console reads before it subscribes — §7.2's page-then-tail handoff."""
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
        page = repository.events(session, settings.lab_id, run_id, after=after,
                                 limit=max(1, min(limit, 1000)))

    # Read AFTER the page, so an event that lands between the two is tailed rather than
    # missed. The reverse order drops anything that arrives in the gap.
    return EventPage(
        events=[row.payload for row in page],
        cursor=page[-1].seq if page else after,
        stream_id=stream.last_id(run_id),
    )


class PlacedNode(BaseModel):
    """A node, where the layout put it, and what the run did to it."""

    id: str
    process: str
    x: int
    y: int
    width: int
    height: int
    tier: int
    inputs: list[str] = []
    outputs: list[str] = []
    done: int = 0
    failed: int = 0
    running: int = 0
    total: int = 0
    attempts: int = 1
    contract_id: str | None = None
    """The step's tool (usability part 7); none for a run drawn from its tasks."""


class DrawnWire(BaseModel):
    from_node: str
    from_port: str
    to_node: str
    to_port: str
    points: list[dict[str, int]]
    active: bool = False
    """**"This edge is active" and nothing more** — §9.2. The consumer is running on what the
    producer wrote, which the event stream supports. A rate would be invented."""
    bytes_moved: int | None = None
    """Only once the consumer finished, because `read_bytes` arrives on `process_completed`."""


class RunGraphOut(BaseModel):
    nodes: list[PlacedNode] = []
    wires: list[DrawnWire] = []
    width: int = 0
    height: int = 0
    inferred: bool = False
    """**The run's artifact is gone** (#613): the nodes are the processes its tasks recorded, in
    the order they started, not the steps a pipeline declared, and there are no wires."""


@router.get("/runs/{run_id}/graph", operation_id="readRunGraph",
            summary="The pipeline's own graph, coloured by what the run did")
def graph(run_id: str, request: Request, response: Response) -> RunGraphOut:
    """**Nothing new is computed** — §9.1. The layout is `dag-core`'s, the same one the builder
    draws, and the colouring is the fold's. A graph that cannot disagree with either.

    **A run whose artifact is gone is drawn from its tasks** (#613, the operator's choice), not
    refused: a 404 drew a finished run's steps as *did not run*. `inferred` says so, and there
    are no wires, because nothing the run recorded says how its steps connect.
    """
    import dag_core
    from wiener_core.graph import coloured, graph_of, recorded

    with db.session_scope() as session:
        row = repository.run(session, settings.lab_id, run_id)
        if row is None:
            raise HTTPException(status_code=404)
        pipeline = _pipeline_of(session, run_id)
        held = _unchanged(request, response, _tag(row, pipeline is not None))
        if held is not None:
            return held
        state = restored(session, settings.lab_id, run_id)

    if pipeline is None:
        drawn, runs = recorded(state)
        laid = dag_core.of(drawn)
    else:
        drawn = graph_of(pipeline)
        laid = dag_core.of(drawn)
        runs = coloured(pipeline, laid, state).nodes
    by_id = {node.id: node for node in runs}
    ports = {node.id: node for node in drawn.nodes}

    finished = {
        node.id for node in runs if node.total and node.done + node.failed == node.total
    }
    return RunGraphOut(
        nodes=[
            PlacedNode(
                id=placed.id, process=by_id[placed.id].process,
                x=placed.x, y=placed.y, width=placed.width, height=placed.height,
                tier=placed.tier,
                inputs=list(ports[placed.id].inputs), outputs=list(ports[placed.id].outputs),
                done=by_id[placed.id].done, failed=by_id[placed.id].failed,
                running=by_id[placed.id].running, total=by_id[placed.id].total,
                attempts=by_id[placed.id].attempts, contract_id=by_id[placed.id].contract_id,
            )
            for placed in laid.nodes
        ],
        wires=[
            DrawnWire(
                from_node=wire.from_node, from_port=wire.from_port,
                to_node=wire.to_node, to_port=wire.to_port,
                points=[{"x": point.x, "y": point.y} for point in wire.points],
                # Active means the consumer is running on what the producer wrote — a fact the
                # stream supports. It stops being active when the consumer stops, not when the
                # data stops flowing, because nothing reports the latter.
                active=(by_id[wire.to_node].running > 0 and wire.from_node in finished),
            )
            for wire in laid.wires
        ],
        width=laid.width, height=laid.height,
        inferred=pipeline is None,
    )


def _pipeline_of(session, run_id: str):
    from wiener_api.services.projection import _artifact_pipeline

    return _artifact_pipeline(session, settings.lab_id, run_id)


class ProcessRowOut(BaseModel):
    """One process's row. **Absent is not zero** — a `null` here means the run was launched
    without `trace.enabled` and nothing was reported, or the run has not reached this process
    at all. The interface renders both as a dash and neither as a number.

    Mirrored from `wiener_core.ProcessRow` rather than reused, the way `/graph`'s models are:
    the wire format is `wiener-api`'s to keep stable, and the pure package's types answer to
    the fold. Declared field by field rather than as a `dict`, because the generated client is
    what stops the two halves drifting and a `dict` reaches TypeScript as nothing at all.
    """

    process: str
    declared: bool = False
    reached: bool = False

    tasks: int = 0
    done: int = 0
    running: int = 0
    failed: int = 0
    cached: int = 0
    attempts_max: int = 1

    memory_asked_bytes: int | None = None
    memory_peak_bytes: int | None = None
    cpus_asked: int | None = None
    cpu_used_pct: float | None = None
    realtime_ms: int | None = None
    queue_wait_ms: int | None = None
    read_bytes: int | None = None
    write_bytes: int | None = None


class OverviewOut(BaseModel):
    rows: list[ProcessRowOut] = []
    steps_declared: int = 0
    """**The only honest denominator** — §5. Nextflow discovers tasks as channels emit, so a
    task-level percentage is a number nobody can source; the artifact declares its steps
    before the run starts. `0` means the artifact could not be read, and the bar draws
    nothing rather than dividing by it."""
    steps_finished: int = 0


@router.get("/runs/{run_id}/overview", operation_id="readOverview",
            summary="One row per process the artifact declares")
def run_overview(run_id: str, request: Request, response: Response) -> OverviewOut:
    """**It does not 404 on an unreadable artifact** — A192, and deliberately unlike `/graph`.
    The counts come from the fold and are true whatever happened to the directory; what is lost
    is the declared list, so every row says `declared: false` and the bar has no denominator.
    """
    from wiener_core.overview import overview

    with db.session_scope() as session:
        row = repository.run(session, settings.lab_id, run_id)
        if row is None:
            raise HTTPException(status_code=404)
        pipeline = _pipeline_of(session, run_id)
        held = _unchanged(request, response, _tag(row, pipeline is not None))
        if held is not None:
            return held
        state = restored(session, settings.lab_id, run_id)

    declared = [step.process for step in pipeline.steps] if pipeline is not None else []
    got = overview(state, declared)
    return OverviewOut(
        rows=[ProcessRowOut(**row.model_dump()) for row in got.rows],
        steps_declared=got.steps_declared,
        steps_finished=got.steps_finished,
    )


def _report_page(run_id: str, fmt: Literal["html", "md"]) -> str | None:
    """The report of one run, or `None` when its `pipeline.yml` cannot be read."""
    from datetime import date
    from importlib import metadata

    from comeni_report.build import build_report
    from comeni_report.facts import ReportInputs, RunFacts
    from wiener_core.overview import overview

    with db.session_scope() as session:
        row = repository.run(session, settings.lab_id, run_id)
        pipeline = _pipeline_of(session, run_id)
        if row is None or pipeline is None:
            return None
        artifact = repository.artifact(session, settings.lab_id, row.artifact_id)
        name = (artifact.name if artifact else "") or ""
        state = restored(session, settings.lab_id, run_id)
    text = artifacts.pipeline_text(row.artifact_id)
    got = overview(state, [step.process for step in pipeline.steps])
    run = RunFacts(phase=str(state.phase), started_ms=state.started_at_ms,
                   ended_ms=state.ended_at_ms, rows=list(got.rows))
    return build_report(ReportInputs(pipeline=pipeline, name=name,
                                     comeni_version=metadata.version("wiener-api"),
                                     made_on=date.today(), pipeline_text=text, run=run), fmt)


@router.get("/runs/{run_id}/report", operation_id="runReport",
            summary="The pipeline report for this run, with how the run went",
            response_class=Response,
            responses={200: {"content": {"text/html": {}, "text/markdown": {}}}})
def run_report(run_id: str, format: Literal["html", "md"] = "html") -> Response:
    """The report Mendel serves for a kept pipeline, made here from the artifact this run used
    (Wiener's own copy, §12) and the run's folded state. **404 when the artifact's
    `pipeline.yml` cannot be read** — unlike `/overview` (A192): a report is the pipeline
    explained, and without the pipeline there is nothing to explain."""
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
    page = _report_page(run_id, format)
    if page is None:
        raise HTTPException(status_code=404,
                            detail="this run's pipeline.yml cannot be read, so there is "
                                   "no pipeline to report on")
    kind, suffix = ("text/html", "html") if format == "html" else ("text/markdown", "md")
    return Response(content=page, media_type=f"{kind}; charset=utf-8",
                    headers={"Content-Disposition":
                             f'inline; filename="run-report-{run_id[:8]}.{suffix}"'})


class AttemptOut(BaseModel):
    """One try, with what it ASKED FOR beside what it TOUCHED.

    **Both halves, or neither is worth showing.** `peak_rss_bytes` alone says a task touched
    47 GB and leaves *was that a lot?* to the reader; `memory_bytes` is the reservation it was
    given, and the pair is what makes 36 → 48 → 72 a story rather than three numbers.

    Every field is nullable, because a run launched without `trace.enabled` recorded none of
    them — **absent rather than zero** (§4.3 finding 6).
    """

    n: int
    status: str
    exit: int | None = None
    signal: str | None = None
    """`SIGKILL` for 137 — the 128+n convention and nothing else.

    **Not a verdict.** *The OOM killer did it* is the sentence a reader wants under a 137 and
    it is an inference: a preemption, a `kill -9` and a cgroup limit are the same code. §18.1
    says nothing explains a failure until W3, and `wiener_core.signals` holds that line with a
    scan rather than with discipline.
    """
    memory_bytes: int | None = None
    peak_rss_bytes: int | None = None
    realtime_ms: int | None = None


class TaskOut(BaseModel):
    """One task row. `tag` is the laboratory's own word for it — A200 — and it is the only
    field here that a laboratory wrote."""

    task_id: int
    process: str
    status: str
    attempts: int = 1
    latest_exit: int | None = None
    last_change_ms: int = 0

    peak_rss_bytes: int | None = None
    realtime_ms: int | None = None
    pct_cpu: float | None = None
    tag: str | None = None

    history: list[AttemptOut] = []
    """Every attempt, in order — **the column `attempts` could never be.**

    `attempts` is a count, and a count cannot show 36 → 48 → 72 GB. The escalation is the
    whole reason retries are kept as history (§5.1) and it was in the JSON blob and out of
    reach of every reader. It ships on a single-attempt task too: even one try carries asked
    beside touched, which no other field on this row does.
    """


class TasksOut(BaseModel):
    tasks: list[TaskOut] = []
    total: int = 0
    """How many the same filters match, not how many are on this page. A table that says
    *404 more* has to know."""


@router.get("/runs/{run_id}/tasks", operation_id="readTasks",
            summary="A run's tasks, filtered, sorted and paged")
def run_tasks(run_id: str, process: str | None = None, status: TaskStatus | None = None,
              retried_only: bool = False, attempt: int | None = None,
              tag: str | None = None,
              sort: str = "task_id", after: int = 0, limit: int = 100) -> TasksOut:
    """**A query, never a fold** — A191. `sort` is a closed vocabulary and an unknown value
    falls back to `task_id` rather than reaching the database.

    **`tag` is scoped to this run and there is no endpoint that lists tags.** Answering *how
    did sampleB do* needs only the filter; answering *which samples exist* would be a distinct
    query over lab strings, which is the deployment-wide search A200 refused. The table already
    shows every tag on the page, so a person picks one from what is in front of them.
    """
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
        query = TaskQuery(process=process, status=status, retried_only=retried_only,
                          attempt=attempt, tag=tag, sort=sort, after=after, limit=limit)
        rows = repository.tasks_page(session, settings.lab_id, run_id, query)
        total = repository.tasks_total(session, settings.lab_id, run_id, query)
        tasks = [
            TaskOut(
                task_id=row.task_id, process=row.process, status=row.status,
                attempts=len(row.attempts or []) or 1, latest_exit=row.latest_exit,
                last_change_ms=row.last_change_ms,
                peak_rss_bytes=row.peak_rss_bytes, realtime_ms=row.realtime_ms,
                pct_cpu=row.pct_cpu,
                tag=(row.labels or [{}])[-1].get("tag"),
                history=[
                    AttemptOut(
                        n=one["n"], status=one["status"], exit=one.get("exit"),
                        signal=signal_of(one.get("exit")),
                        memory_bytes=one.get("memory_bytes"),
                        peak_rss_bytes=one.get("peak_rss_bytes"),
                        realtime_ms=one.get("realtime_ms"),
                    )
                    for one in sorted(row.attempts or [], key=lambda a: a["n"])
                ],
            )
            for row in rows
        ]

    return TasksOut(tasks=tasks, total=total)


@router.get("/runs/{run_id}/series", operation_id="readSeries",
            summary="What this run held over time, and which curves are honest")
def run_series(run_id: str) -> Series:
    """**A query, never a fold** — `rn-blocked`, and A191's rule that a board is a query.

    `projection.state_of` replays every event a run ever produced; `run_task.attempts` is a
    column holding the same attempts, written by the projection when the row was written. A
    5,000-task run is 15,000 events to fold and one indexed `SELECT` to read.

    Every decision about *which* curves are honest belongs to `wiener_core.series`, which is
    pure and reads no clock. This route reads rows and hands them over.
    """
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
        rows = repository.attempts_of(session, settings.lab_id, run_id)

    attempts = [Attempt.model_validate(one) for row in rows for one in (row or [])]
    return series(attempts)


class CancelRequest(BaseModel):
    """Why somebody is stopping this run. **Free text, displayed and never interpreted.**"""

    why: str = ""


class Cancelled(BaseModel):
    outcome: str
    """`signalled` or `already_gone` — **what the verb did, not what was asked.** An audit that
    records only the request is an audit of intentions, and a reader chasing an orphaned
    container needs the difference."""

    message: str


@router.post("/runs/{run_id}/cancel", operation_id="cancelRun",
             summary="Stop a run, and record that somebody asked")
async def cancel_run(run_id: str, body: CancelRequest) -> Cancelled:
    """**The first verb Wiener has ever had** — `wiener.md` §11, and Plan 6 phase 1.

    §11 makes this a closed vocabulary of five where every verb is a typed `Intent` requiring
    approval by a named human and leaving an audit line. Cancel is first because §11 calls it
    *"the only one that needs no artifact"*, which is an argument for building the machinery
    under the cheapest verb rather than for skipping it.

    **`who` is what this deployment actually knows, which is not a person.** §11 says *approval
    by a named human* and there is no authenticated principal until §12.1's accounts land —
    `WIENER_API_TOKEN` is the only boundary and `submitted_by` is already hardcoded
    `"operator"`, which `page-5` calls decoration. Recording `"operator"` here is that same
    limit, stated rather than dressed up. **Do not read `run_intent.who` as an identity until
    something authenticates one.**

    **Where it runs** is `control.cancel`: a started run is cancelled by the worker that holds
    its process (audit 5). A refusal is a `409` and its message is a sentence somebody can act
    on — *this run is already succeeded*, not *cannot cancel*.
    """
    try:
        outcome, message = await control.cancel(run_id, who="operator", why=body.why)
    except verbs.Refused as refusal:
        raise HTTPException(status_code=409, detail=str(refusal)) from refusal
    return Cancelled(outcome=outcome, message=message)


@router.get("/runs/{run_id}/timeline", operation_id="readTimeline",
            summary="Where every attempt sat in time, packed into lanes")
def run_timeline(run_id: str) -> Timeline:
    """**A query, never a fold** — the same shape as `/series` one endpoint above.

    `page-5` listed the timeline under *"BLOCKED, FAKE, OR NOT YET PROJECTED"*, on the grounds
    that attempt windows *"are inside `run_task.attempts` but are not projected as columns"*.
    That was true of the columns and never of the data: `Attempt.start_ms` and `complete_ms`
    have been written into that JSON since W2, so nothing had to be measured, admitted or
    migrated — only read.

    **Derived columns were the other option and are the wrong one here.** A191 earned its three
    columns so a *table* could `ORDER BY`; the timeline reads every attempt of every task at
    once and orders by nothing, so an endpoint over the pure verb is `series`'s shape and this
    is `series`'s question.

    Every decision about how bars pack, when the stack stops and what an open bar means belongs
    to `wiener_core.timeline`, which is pure and reads no clock. This route reads rows and hands
    them over.
    """
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
        rows = repository.task_windows(session, settings.lab_id, run_id)
        # **Not a 404 when the artifact cannot be read** — A192, the same call `/overview`
        # makes. The windows come from the fold and are true whatever happened to the
        # directory; what is lost is the declared order, so the lanes are the ones the run
        # actually reached.
        pipeline = _pipeline_of(session, run_id)

    declared = [step.process for step in pipeline.steps] if pipeline is not None else []
    return lanes(
        [(task_id, process, [Attempt.model_validate(one) for one in attempts])
         for task_id, process, attempts in rows],
        declared,
    )


class ResultFile(BaseModel):
    """One published file. Every field is read off the filesystem; nothing is inferred."""

    process: str
    """The directory `publishDir` put it in, which is the process name lowercased. Read back
    rather than joined to the artifact: what is on disk is what the run actually produced."""
    name: str
    """Relative to the process directory, so nothing here is an absolute path."""
    size_bytes: int
    modified_ms: int
    viewable: bool = False
    """Whether a browser can show it: text, HTML, an image or a PDF. A BAM or a gzip cannot."""
    kind: str = "other"
    """What it is, from its name (`wiener_api.outputs`): a table, an alignment, an index."""


class ResultsOut(BaseModel):
    """What a run published, and — when it published nothing — which kind of nothing.

    **Three absences, and they are different facts.** `rn-absence`'s rule and
    `ProcessRow.reported_resources` are the shape being copied: an empty list for all three
    would say *this run produced no output* about a run that has not started, about a run whose
    pipeline predates publishing entirely, and about a run that genuinely made nothing.
    """

    files: list[ResultFile] = []
    total: int = 0
    """How many the run published, not how many are on this page."""
    bytes: int = 0
    """The size of everything it published, not of this page."""
    published: bool
    """Whether this run has a results directory at all. `False` means the run was launched
    before `publishDir` existed, or has not reached `launch()` — never that it made nothing."""
    home: Homecoming = Homecoming()
    """Whether everything published is here: a cluster's results are copied home afterwards."""


@router.get("/runs/{run_id}/results", operation_id="readResults",
            summary="What a run published")
def run_results(run_id: str, after: int = 0, limit: int = 200) -> ResultsOut:
    """A directory walk, and deliberately nothing more.

    **Nothing here resolves anything** — the 2026-08-19 audit found every registry-touching
    screen cost ~250ms warm, and a results list has no reason to be one of them.

    **Paged, because a 5,000-task run publishes more than a page.** W2 shipped a console that
    fetched once at 200 and subscribed, and it was invisible on every run anybody had because
    the largest was five tasks. Same mistake, same file, one endpoint along.

    `lab_id` is enforced the way `repository.py`'s header asks: this hands back filenames, and a
    filter you can forget is a leak.
    """
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)

    root = launcher.results_dir(run_id)
    if not root.is_dir():
        return ResultsOut(published=False)

    found = results_zip.published(root)
    page = found[after:after + limit]
    return ResultsOut(
        files=[
            ResultFile(
                process=path.relative_to(root).parts[0],
                name="/".join(path.relative_to(root).parts[1:]) or path.name,
                size_bytes=path.stat().st_size,
                modified_ms=int(path.stat().st_mtime * 1000),
                viewable=_viewable(path),
                kind=kind_of_file("/".join(path.relative_to(root).parts[1:]) or path.name).kind,
            )
            for path in page
        ],
        total=len(found),
        bytes=sum(path.stat().st_size for path in found),
        published=True,
        home=Homecoming.of(launcher.work_dir(run_id)),
    )


@router.post("/runs/{run_id}/results/fetch", status_code=202, operation_id="fetchResults",
             summary="Copy a finished run's results home again")
async def fetch_results(run_id: str) -> Homecoming:
    """For a run on a cluster whose results did not all arrive: they are still there until the
    run's working files are cleared."""
    with db.session_scope() as session:
        row = repository.run(session, settings.lab_id, run_id)
        if row is None:
            raise HTTPException(status_code=404)
        phase, cleared = row.phase, row.work_cleared_at is not None
    home = Homecoming.of(launcher.work_dir(run_id))
    if phase not in ENDED or home.state != "incomplete" or cleared:
        raise HTTPException(status_code=409, detail=(
            "this run's files on the cluster were cleared" if cleared
            else "this run's results are not waiting to be fetched"))
    Homecoming(state="away").write(launcher.work_dir(run_id))
    await jobs.enqueue("fetch_results_job", run_id)
    return Homecoming(state="away")


@router.get("/runs/{run_id}/pipeline", operation_id="readRunPipeline",
            summary="The pipeline file a run used", response_class=PlainTextResponse)
def run_pipeline(run_id: str) -> PlainTextResponse:
    """The file itself: what ran, whatever its analysis has become since."""
    with db.session_scope() as session:
        row = repository.run(session, settings.lab_id, run_id)
        if row is None:
            raise HTTPException(status_code=404)
        artifact_id = row.artifact_id
    try:
        text = artifacts.pipeline_text(artifact_id)
    except OSError:
        raise HTTPException(status_code=404,
                            detail="this run's pipeline file is no longer kept") from None
    return PlainTextResponse(text)


@router.get("/runs/{run_id}/manifest", operation_id="readRunManifest",
            summary="The data a run read, and where each file went")
def run_manifest(run_id: str) -> Manifest:
    """As it was when the run was sent, whatever the analysis holds now. A 404 for a run from before
    0.0.5, which kept none."""
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
    found = Manifest.of(launcher.work_dir(run_id))
    if found is None:
        raise HTTPException(status_code=404, detail="this run kept no record of its data")
    return found


@router.get("/runs/{run_id}/results.zip", operation_id="downloadResults",
            summary="Everything a finished run published, and its report, as a zip",
            response_class=StreamingResponse,
            responses={200: {"content": {"application/zip": {}}}})
def download_results(run_id: str) -> StreamingResponse:
    """Written as it is sent, so its size costs no disk. A run that has not finished is a 409: its
    files may still be changing, and a half-written one would break the zip."""
    with db.session_scope() as session:
        row = repository.run(session, settings.lab_id, run_id)
        if row is None:
            raise HTTPException(status_code=404)
        phase = row.phase
    if phase not in ENDED:
        raise HTTPException(status_code=409, detail="this run has not finished, so its results "
                                                    "may still change")
    if Homecoming.of(launcher.work_dir(run_id)).state == "away":
        raise HTTPException(status_code=409, detail="this run's results are still being copied "
                                                    "home")
    root = launcher.results_dir(run_id)
    if not root.is_dir() or not results_zip.published(root):
        raise HTTPException(status_code=404, detail="this run published no results")
    files = results_zip.entries(root, _report_page(run_id, "html"))
    return StreamingResponse(
        zip_stream(files), media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="results-{run_id[:8]}.zip"',
                 "X-Accel-Buffering": "no"})


@router.get("/runs/{run_id}/results/file", operation_id="readResultFile",
            summary="One file a run published", response_class=FileResponse)
def run_result_file(run_id: str, process: str, name: str) -> FileResponse:
    """**Open**, on Run's Outputs (#511): a file under this run's results, as `results` lists it.

    Resolved and checked to stay under the run's own results folder, so a name that climbs out
    (`..`, an absolute path, a link) is not served. `lab_id` scopes it as the list does."""
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            raise HTTPException(status_code=404)
    root = launcher.results_dir(run_id).resolve()
    path = (root / process / name).resolve()
    if not path.is_relative_to(root) or path.parent == root.parent or not path.is_file():
        raise HTTPException(status_code=404)
    served = FileResponse(path, filename=path.name, content_disposition_type="inline")
    kind = (served.media_type or "").split(";")[0]
    # **Text is shown, not downloaded** (walk 2026-11-17): a browser downloads a
    # `text/tab-separated-values` table or a `.out` log; as plain text it opens in the tab.
    if kind not in _ACTIVE and not _shown(kind) and _is_text(path):
        served = FileResponse(path, filename=path.name, content_disposition_type="inline",
                              media_type="text/plain; charset=utf-8")
    # **A report runs in its own origin** (Checkpoint D): a QC report carries a tool's scripts
    # and text from the samples; sandboxed, without allow-same-origin, it cannot reach the app's
    # API or its terminal, while its own charts still draw.
    if (served.media_type or "").split(";")[0] in _ACTIVE:
        served.headers["Content-Security-Policy"] = "sandbox allow-scripts allow-popups"
    # Every result is what its type says, never sniffed into something else (final review).
    served.headers["X-Content-Type-Options"] = "nosniff"
    return served


def _shown(kind: str) -> bool:
    """A type a browser shows as it is: an image, a PDF, or text it renders."""
    return kind.startswith("image/") or kind in {"application/pdf", "text/plain", "text/html"}


def _is_text(path: Path) -> bool:
    """Text, by its first bytes: no NUL, and UTF-8 (a character cut at the end is allowed)."""
    with path.open("rb") as handle:
        head = handle.read(4096)
    if b"\0" in head or head.startswith(b"\x1f\x8b"):
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as cut:
        return cut.start >= len(head) - 3
    return True


def _viewable(path: Path) -> bool:
    kind = mimetypes.guess_type(path.name)[0] or ""
    return kind in _ACTIVE or _shown(kind) or _is_text(path)


_ACTIVE = frozenset({"text/html", "application/xhtml+xml", "image/svg+xml", "text/xml",
                     "application/xml"})




@router.websocket("/runs/{run_id}/stream")
async def tail(socket: WebSocket, run_id: str) -> None:
    """The live tail, resumed from where a page of the record ended.

    **Closes when the run is terminal AND the stream is drained**, never on the first terminal
    event: §4.3 finding 3 is that `error` arrived *after* `completed`, so a socket that hangs
    up on the first one shows a failed run as successful and then goes quiet.

    The `from` query parameter is the `stream_id` the events page handed over (§7.2). Absent,
    it starts at the tail's current end rather than replaying — a subscriber with no page
    behind it asked to watch, not to catch up.
    """
    resume = socket.query_params.get("from") or "$"
    with db.session_scope() as session:
        if repository.run(session, settings.lab_id, run_id) is None:
            await socket.close(code=4404)
            return

    await socket.accept()
    redis = stream.async_client()
    try:
        while True:
            entries = await stream.aread(redis, run_id, resume, block_ms=1_000, count=100)
            for entry_id, fields in entries:
                resume = entry_id
                await socket.send_text(fields["json"])

            if not entries:
                # Drained. Only now does a terminal phase mean the run is over — the phase is
                # read from the projection rather than from the last event, because the fold
                # is what decides terminality and it takes both events into account.
                with db.session_scope() as session:
                    row = repository.run(session, settings.lab_id, run_id)
                    if row is not None and row.phase in ENDED:
                        await socket.close(code=1000)
                        return
    except WebSocketDisconnect:
        return
    finally:
        if redis is not stream._async_client:
            await redis.aclose()
