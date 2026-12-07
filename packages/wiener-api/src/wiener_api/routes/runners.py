"""Where runs can execute (#618): the run sheet's choice, Settings → Check, and what a run on a
remote runner would copy, said before it is launched (safety audit D1, D7)."""

import os

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, JsonValue

from wiener_api import runners
from wiener_api.runners.batch import BatchRunner
from wiener_api.services import launcher
from wiener_api.settings import settings

router = APIRouter(prefix="/api/wiener/runners", tags=["runners"])


class RunnerView(BaseModel):
    name: str
    label: str
    kind: str
    remote: bool
    """Its steps run elsewhere, so the files a run uses are copied there for that run."""
    destination: str = ""
    """Where those copies go, e.g. `s3://lab-bucket/comeni/`; empty for this machine."""


class RunnerProblem(BaseModel):
    name: str
    why: list[str]


class RunnersPage(BaseModel):
    runners: list[RunnerView]
    unusable: list[RunnerProblem]
    """Configured runners that cannot be built, and why: shown in Settings, never offered."""


def _view(runner: runners.Runner) -> RunnerView:
    remote = isinstance(runner, BatchRunner)
    return RunnerView(name=runner.name, label=runner.label, kind=runner.kind, remote=remote,
                      destination=runner.store.uri("") if remote else "")


def _runner(name: str) -> runners.Runner:
    found = runners.of_installation().runners.get(name)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no runner {name}")
    return found


@router.get("", operation_id="listRunners", summary="Where runs can execute")
def list_runners() -> RunnersPage:
    built = runners.of_installation()
    return RunnersPage(
        runners=[_view(r) for _, r in sorted(built.runners.items(),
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
    problems = [p.what for p in _runner(name).check()]
    return Checked(name=name, ok=not problems, problems=problems)


class CopiesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    params: dict[str, JsonValue]


class Copies(BaseModel):
    """What a run on this runner would copy off this machine, before anything is."""

    destination: str
    files: int
    bytes: int


@router.post("/{name}/copies", operation_id="previewRunnerCopies",
             summary="What a run would copy to a remote runner, before it is launched")
def preview_copies(name: str, body: CopiesIn) -> Copies:
    """Counted from the same paths the launcher would stage, each once, and only those inside the
    data roots: the run is refused anyway if any other is named."""
    runner = _runner(name)
    if not isinstance(runner, BatchRunner):
        return Copies(destination="", files=0, bytes=0)
    paths = sorted({p for value in body.params.values() for p in launcher._paths(value)})
    roots = settings.data_roots
    outside = set(launcher.paths_outside({"p": paths}, roots)) if roots else set()
    counted = [p for p in paths if p not in outside and os.path.isfile(p)]
    return Copies(destination=runner.store.uri(""), files=len(counted),
                  bytes=sum(os.path.getsize(p) for p in counted))
