"""Where runs can execute (#618): the run sheet's choice, Settings → Check, and what a run on a
remote runner would copy, said before it is launched (safety audit D1, D7)."""

import os
from datetime import UTC, datetime

from comeni_core.data.placement import PlaceClash, is_cloud, plan
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, JsonValue

from wiener_api import db, repository, runners
from wiener_api.models import RunnerCheck
from wiener_api.services import admission, launcher
from wiener_api.settings import settings

router = APIRouter(prefix="/api/wiener/runners", tags=["runners"])


class RunnerView(BaseModel):
    name: str
    label: str
    kind: str
    kind_label: str
    """The kind as a person reads it: *AWS Batch*, *Cluster over SSH*."""
    detail: str = ""
    """What it is, after its label: its kind, or a cluster's scheduler; empty for this machine."""
    how_it_runs: str = ""
    """Where Nextflow and the steps run, in one sentence."""
    remote: bool
    """Its steps run elsewhere, so the files a run uses are copied there for that run."""
    destination: str = ""
    """Where those copies go, e.g. `s3://lab-bucket/comeni/`; empty for this machine."""
    summary: str = ""
    """One line under its name: where, and on what."""
    checked_at: datetime | None = None
    """When it was last checked; `None` when never."""
    problems: list[str] = []
    """What that check found; empty when it found nothing."""


class RunnerProblem(BaseModel):
    name: str
    why: list[str]


class RemovedPlace(BaseModel):
    name: str
    label: str


class RunnersPage(BaseModel):
    default: str = runners.LOCAL
    """The place a run goes when nobody chose one: this machine."""
    runners: list[RunnerView]
    unusable: list[RunnerProblem]
    """Configured runners that cannot be built, and why: shown in Settings, never offered."""
    removed: list[RemovedPlace] = []
    """Places since removed, kept so their runs keep their label; never offered."""
    worker: bool | None
    """Whether a worker is here to start queued runs; `None` when Redis cannot say. Without one,
    runs wait in the queue and nothing starts them (the run queue in Postgres, goal 7)."""


def _view(runner: runners.Runner, checks: dict) -> RunnerView:
    checked_at, problems = checks.get(runner.name, (None, []))
    return RunnerView(name=runner.name, label=runner.label, kind=runner.kind,
                      kind_label=runner.kind_label, detail=runner.detail(),
                      how_it_runs=runner.how_it_runs(), remote=runner.remote,
                      destination=runner.destination_uri(),
                      summary=runner.summary(), checked_at=checked_at, problems=problems)


def _checks() -> dict:
    with db.session_scope() as session:
        return repository.checks(session, settings.lab_id, RunnerCheck)


def _runner(name: str) -> runners.Runner:
    found = runners.of_installation().runners.get(name)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no runner {name}")
    return found


def _removed() -> list[RemovedPlace]:
    from wiener_api import db, repository
    from wiener_api.settings import settings

    with db.session_scope() as session:
        return [RemovedPlace(name=r.name, label=str(r.record.get("label") or r.name))
                for r in repository.places(session, settings.lab_id) if r.removed_at is not None]


@router.get("", operation_id="listRunners", summary="Where runs can execute")
async def list_runners() -> RunnersPage:
    import asyncio

    from wiener_api.services import control

    # Database reads off the event loop; Redis is asked on it.
    built = await asyncio.to_thread(runners.of_installation)
    checks = await asyncio.to_thread(_checks)
    removed = await asyncio.to_thread(_removed)
    present = await control.present_hosts()
    return RunnersPage(
        removed=removed,
        worker=None if present is None else bool(present),
        runners=[_view(r, checks) for _, r in sorted(built.runners.items(),
                                             key=lambda item: (item[0] != runners.LOCAL, item[0]))],
        unusable=[RunnerProblem(name=n, why=[p.what for p in ps])
                  for n, ps in sorted(built.problems.items())])


class Checked(BaseModel):
    name: str
    ok: bool
    problems: list[str]


@router.post("/{name}/check", operation_id="checkRunner",
             summary="Whether a runner can launch now: its store and its queue")
def check_runner(name: str) -> Checked:
    """Checked now, and remembered: Settings and the run sheet show when, and what it found."""
    problems = [p.what for p in _runner(name).check()]
    with db.session_scope() as session:
        repository.record_check(session, settings.lab_id, RunnerCheck, name, datetime.now(UTC),
                                problems)
    return Checked(name=name, ok=not problems, problems=problems)


class Unsaved(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record: dict[str, JsonValue]
    """One `running.runners` record as the form holds it. A secret left `None` is the one
    stored under the same name, so editing a runner checks without retyping its key."""


@router.post("/check", operation_id="checkUnsavedRunner",
             summary="Whether a runner would work, before it is saved")
def check_unsaved(body: Unsaved) -> Checked:
    """Built through the same registry as a saved runner, checked, and forgotten: nothing is
    stored and nothing remembered. A record that cannot be built answers with why."""
    from comeni_core.settings import catalogue

    from wiener_api.services.installation import installation

    record = dict(body.record)
    name = str(record.get("name") or "")
    stored = next((r for r in installation().get(catalogue.RUNNERS) or []
                   if r and r.get("name") == name), None)
    if stored:
        for field in catalogue.RUNNERS.fields:
            key = field.field_name
            if field.kind.value == "secret" and record.get(key) in (None, ""):
                record[key] = stored.get(key)
    built = runners.configured([record])
    if name in built.problems or name not in built.runners:
        why = [p.what for p in built.problems.get(name, [])] or ["this runner could not be built"]
        return Checked(name=name, ok=False, problems=why)
    problems = [p.what for p in built.runners[name].check()]
    return Checked(name=name, ok=not problems, problems=problems)


class CopiesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    params: dict[str, JsonValue]


class RefusalView(BaseModel):
    """Why a run with these values would be refused, by the checks its submit runs."""

    model_config = ConfigDict(extra="forbid")

    code: str
    says: str


class Copies(BaseModel):
    """What a run on this runner would do with the files it names, before anything is sent."""

    destination: str
    in_place: int
    """Files the tasks read where they are."""
    files: int
    """Files copied for the run."""
    bytes: int
    """The size of those copies."""
    cannot: list[str] = []
    """Why this place cannot read the cloud data the run names (#516); empty when it can."""
    refusals: list[RefusalView] = []
    """Why a run with these values would be refused (`services.admission`); empty when it may go."""
    downloads: int = 0
    """Cloud files Nextflow downloads into the run's work folder, through signed links (#654):
    those this place's steps do not read from the bucket themselves."""


@router.post("/{name}/copies", operation_id="previewRunnerCopies",
             summary="What a run would read in place and what it would copy, before it is sent")
def preview_copies(name: str, body: CopiesIn) -> Copies:
    """Counted from the files placement gives the run, each once; the runner says which it reads
    in place (`Runner.reads_in_place`). Refused values are said by the submit's own checks."""
    runner = _runner(name)
    request = admission.AdmissionRequest.of(body.params, runner=runner)
    refusals = [RefusalView(code=r.code, says=r.says()) for r in admission.admit(request)]
    cloud, known = launcher.cloud_uris(body.params), request.sources
    # Counted from the files placement would give the run (each once), as staging sends them.
    try:
        placed = plan(dict(body.params)).files
    except PlaceClash:
        placed = []
    counted = [p.file.at for p in placed if not is_cloud(p.file.at) and os.path.isfile(p.file.at)]
    copied = [p for p in counted if not runner.reads_in_place(p)]
    # A cloud object is read from its bucket where the place's steps can, else downloaded into
    # the run's work folder through a signed link (#651, #654).
    cannot: list[str] = []
    in_bucket = 0
    if known is not None:
        cannot = runner.cannot_read(launcher.pattern_sources(body.params, known))
        in_bucket = sum(1 for u in cloud if (s := known.owner(u)) and runner.reads_bucket(s))
    return Copies(destination=runner.destination_uri(),
                  in_place=len(counted) - len(copied) + in_bucket,
                  files=len(copied), bytes=sum(os.path.getsize(p) for p in copied),
                  cannot=cannot, downloads=len(cloud) - in_bucket, refusals=refusals)
