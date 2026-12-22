"""Launching the head process, and the config that makes it report.

**Two things go in `-c site.config` and neither may enter the artifact**
(`docs/design/execution-boundary.md` §6): where the executor runs, and where to post events.
`trace.enabled` is the third, and it is what `docs/design/wiener.md` §4.3 finding 6 is about —
without it fifteen resource fields never arrive and the dashboard is empty for a reason nothing
on screen would explain.
"""

import fcntl
import json
import logging
import os
import pathlib
import pty
import shutil
import socket
import struct
import subprocess
import termios
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from comeni_core.data.params import Pattern, Staged, StagedSample, shape_of
from comeni_core.data.placement import (
    Cloud,
    PlaceClash,
    Unplaceable,
    is_cloud,
    params_files,
)
from comeni_core.diagnostics import coded
from wiener_core.state import RunPhase

from wiener_api import db, repository
from wiener_api.models import Run
from wiener_api.runners.base import Runner
from wiener_api.runners.home import Homecoming
from wiener_api.runners.local import LocalRunner
from wiener_api.services import projection
from wiener_api.services.artifacts import Altered, run_identity
from wiener_api.services.manifest import Manifest
from wiener_api.settings import settings

log = logging.getLogger(__name__)



def work_dir(run_id: str) -> Path:
    """Server-chosen, from an opaque id. Never a client-supplied path."""
    return settings.work_root / run_id


def params_path(run_id: str) -> Path:
    """Where a run's parameters wait for launch: in its own directory, never in a table
    (invariant 15), so deleting the run deletes them and a lost queue loses none (#273)."""
    return work_dir(run_id) / "params.json"


def write_params(run_id: str, params: dict[str, object]) -> None:
    path = params_path(run_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(params, indent=2, sort_keys=True))


def results_dir(run_id: str) -> Path:
    """Where this run's published outputs land — **a site fact, chosen here.**

    The emitted pipeline publishes to `params.outdir` and declares it `null`, because where a
    laboratory keeps its results is not a property of the pipeline (`emit.py`'s `PUBLISH_DIR`).
    Wiener supplies the value, from the same server-chosen opaque id `work_dir` uses, so no path
    is ever accepted from a client.

    Inside the run's own directory rather than beside it: a run's outputs, its work directory,
    its `site.config` and its `params.json` are one thing to keep or delete.
    """
    return work_dir(run_id) / "results"


WEBLOG_PLUGIN = "nf-weblog@1.2.0"
"""Nextflow 26 reports run events only through this plugin (#471). The image installs the
same version at build (`Dockerfile`), so a run never downloads it."""


class NoRunner(LookupError):
    """The run names a runner this installation no longer has (`MW0104`)."""


def runner_for(run: Run) -> Runner:
    """The run's runner, built now from Settings (#618), so a changed key reaches the next
    launch. A runner removed since the run was submitted is refused, never replaced by another."""
    from wiener_api import runners

    name = getattr(run, "runner", None) or runners.LOCAL
    if name == runners.LOCAL:
        return LocalRunner()
    found = runners.of_installation().runners.get(name)
    if found is None:
        raise NoRunner(coded("MW0104", f"run {run.id} names runner {name!r}, which this "
                                       "installation does not have"))
    return found


def site_config(run: Run, runner: Runner | None = None) -> str:
    """The runner's own site facts, then what every run needs: reporting to the ingest app and
    the trace. **No secret is ever in this file** (audit D3): credentials reach Nextflow through
    its environment."""
    runner = runner or runner_for(run)
    url = f"{runner.ingest_url(run, settings.ingest_base_url)}/events/{run.id}/{run.ingest_secret}"
    return (
        runner.site_config(run) +
        "// Written by Wiener at launch. Site facts only — never the artifact.\n"
        f"plugins {{\n    id '{WEBLOG_PLUGIN}'\n}}\n"
        "weblog {\n"
        "    enabled = true\n"
        f"    url = '{url}'\n"
        "}\n"
        "trace {\n"
        "    enabled = true\n"
        "    overwrite = true\n"
        "}\n"
    )


def command(run: Run, workdir: str, has_params: bool = False,
            runner: Runner | None = None) -> list[str]:
    """The head process's argv.

    **Two profiles, never one.** The emitted config separates the executor from the container
    runtime, and its own `k8s` profile says so: `-profile k8s,docker -c site.config`. Site
    facts name *which* profile, never restate what it means.

    **`-params-file`, not a splice of `--input`.** The values a laboratory supplies fill the
    artifact's declared nulls, and there may be any number of them — a file is Nextflow's own
    mechanism for that, it survives values a shell would mangle, and it leaves a readable
    record of what this run was given beside the config that ran it.
    """
    runner = runner or runner_for(run)
    argv = [
        "nextflow", "run", ".",
        "-profile", ",".join(p for p in (runner.profile, settings.container_profile) if p),
        "-c", f"{workdir}/site.config",
        "-w", runner.work_uri(run, Path(workdir)),
        # **`--outdir` here and NOT in `site.config`, and it is not a preference.**
        # `publishDir`'s `enabled:` is an expression Nextflow evaluates while reading the
        # `process {` scope. A `-c` file is layered on top, and a `profiles {` block is read
        # after — so neither can switch publishing on, while a command-line param can, because
        # those are injected before parsing. Measured against a real stub run on 2026-08-30: a
        # profile-set `outdir` published nothing with every process green; the same config with
        # `--outdir` published 41 files. `gates.py` carries the same line for the same reason.
        "--outdir", str(results_dir(run.id)),
        "-name", f"wiener-{run.id}",
    ]
    if has_params:
        argv += ["-params-file", f"{workdir}/params.json"]
    return argv


def process_started_at(pid: int) -> float | None:
    """When this pid began, from `/proc/<pid>/stat` field 22 — **the thing that makes a pid an
    identity**.

    Pids are reused. A cancel that signals a recycled one kills a stranger's process, which on
    a laptop is plausibly the user's editor and on a shared host is somebody else's run. The
    number alone cannot tell the two apart; the number *and* the start time can, because a
    process cannot inherit both.

    `None` where `/proc` is not readable — macOS, or a hardened container. The caller treats
    that as *cannot verify*, and `cancel` refuses rather than signalling on a pid alone:
    refusing costs a person one manual `kill`, and guessing wrong costs somebody a process
    they never offered up.
    """
    try:
        fields = pathlib.Path(f"/proc/{pid}/stat").read_text()
        # The comm field is parenthesised and may contain spaces, so split after its close.
        return float(fields[fields.rindex(")") + 2:].split()[19])
    except (OSError, ValueError, IndexError):
        return None


CONSOLE = "console.log"
"""Everything Nextflow printed, in the run's folder: Run → Console replays and follows it (#511)."""

CONSOLE_SIZE = (40, 160)
"""The terminal Nextflow is given, rows and columns: wide enough for its progress lines."""


def _tee(master: int, path: Path) -> None:
    """Copy what Nextflow prints into `console.log` until its terminal closes."""
    with path.open("ab") as out:
        while True:
            try:
                data = os.read(master, 65536)
            except OSError:  # the child closed its side: the run is over
                break
            if not data:
                break
            out.write(data)
            out.flush()
    os.close(master)


def _spawn(argv: list[str], cwd: Path,
           env: dict[str, str] | None = None) -> subprocess.Popen[bytes]:
    """The subprocess seam, so a test can stand in for Nextflow — the same reason
    `mendel_api.services.gates._run` exists: CI has no Nextflow and a rule only a developer
    machine can check is a rule nobody checks.

    **Under a pseudo-terminal** (#511): Nextflow draws its live progress only for a terminal, and
    Run → Console shows exactly what it drew. Its output is copied into the run's `console.log`
    by a thread that lasts as long as the terminal does."""
    master, slave = pty.openpty()
    rows, cols = CONSOLE_SIZE
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    env = {**os.environ, **(env or {}), "TERM": "xterm-256color", "COLUMNS": str(cols),
           "LINES": str(rows)}
    spawned = subprocess.Popen(argv, cwd=cwd, stdin=slave, stdout=slave, stderr=slave, env=env,
                               start_new_session=True)
    os.close(slave)
    threading.Thread(target=_tee, args=(master, Path(cwd) / CONSOLE), daemon=True,
                     name=f"console-{Path(cwd).name}").start()
    # **Reaped when it ends** (#593): nothing else waits on it, and an unwaited child stays a
    # zombie until the worker exits. Cancelling signals it by pid, which this does not touch.
    threading.Thread(target=spawned.wait, daemon=True, name=f"reap-{Path(cwd).name}").start()
    return spawned


def cloud_uris(params: dict[str, object]) -> list[str]:
    """Every cloud object a run's parameters name, each once, sorted."""
    return sorted({found.uri for found in params_files(params) if isinstance(found, Cloud)})


def staged_cloud(params: dict[str, object]) -> dict[str, list[StagedSample]]:
    """Parameters whose staged samples are cloud objects (#516), by name."""
    shapes = {name: shape_of(value) for name, value in params.items()}
    return {name: shape.stage for name, shape in shapes.items()
            if isinstance(shape, Staged) and any(is_cloud(f) for s in shape.stage for f in s.files)}


def unplaceable(params: dict[str, object]) -> Unplaceable | None:
    """The first file a run's parameters name that Comeni cannot place (`~`, a store it does not
    read, a path that climbs out), or `None`."""
    return next((f for f in params_files(params) if isinstance(f, Unplaceable)), None)


def cloud_patterns(params: dict[str, object], known) -> tuple[dict[str, object], str]:
    """Each parameter of staged cloud samples as the pattern that reads them in place
    (`sources.in_place_pattern`), or the first reason one cannot be."""
    from wiener_api import sources

    out = dict(params)
    for name, samples in staged_cloud(params).items():
        pattern, why = sources.in_place_pattern(samples, known)
        if pattern is None:
            return params, why
        # Marked, so staging hands it to Nextflow as it is rather than signing it as a file.
        out[name] = Pattern(pattern=pattern).model_dump()
    return out, ""


def patterned(params: dict[str, object], known) -> dict[str, object]:
    """`params` with each parameter of staged cloud samples as the pattern that reads them in
    place. Admission (`PatternsFit`) refuses a run whose samples have none, before this."""
    return cloud_patterns(params, known)[0] if staged_cloud(params) else params


def pattern_sources(params: dict[str, object], known) -> list:
    """The sources a saved direct pipeline's staged cloud samples are read from by pattern:
    the only reading that needs a place with the keys (`Runner.reads_pattern`), each once."""
    uris = cloud_uris({name: [f for s in samples for f in s.files]
                       for name, samples in staged_cloud(params).items()})
    found = {s.name: s for uri in uris if (s := known.owner(uri)) is not None}
    return [found[name] for name in sorted(found)]


def unreadable(params: dict[str, object], known) -> str:
    """Why one of the cloud objects this run names cannot be read now, or `""`.

    A signed link is computed, never checked, so wrong keys would only show inside Nextflow
    minutes later. One object of each source is read (one byte) before the run starts."""
    from wiener_api.runners.store import StoreError

    first: dict[str, str] = {}
    for uri in cloud_uris(params):
        source = known.owner(uri)
        if source is not None:
            first.setdefault(source.name, uri)
    for name in sorted(first):
        source = known.sources[name]
        try:
            source.store.head(source.key_of(first[name]), 1)
        except StoreError as failed:
            return f"{source.label} could not be read: {failed}"
    return ""


def paths_outside(params: dict[str, object], roots: list[pathlib.Path],
                  owned=None) -> list[str]:
    """The files in `params` a run may not read (#508), by the one rule (`placement.file_at`): a
    local file not resolving inside one of `roots` (a link is followed first, so one cannot lead
    out), a cloud object outside every configured source (`owned`, #516), and anything that names
    no place at all."""
    resolved = [pathlib.Path(r).resolve() for r in roots]
    outside = []
    for found in params_files(params):
        if isinstance(found, Unplaceable):
            outside.append(found.text)
        elif isinstance(found, Cloud):
            if owned is None or not owned(found.uri):
                outside.append(found.uri)
        elif not any(pathlib.Path(found.path).resolve().is_relative_to(root) for root in resolved):
            outside.append(found.path)
    return outside


class Stopped(Exception):
    """This run ends before Nextflow starts, for the reason it carries."""


STOPPED = "stopped.txt"
"""Why a run ended before Nextflow could say: in its own folder, because the reason may name a
file, and no table holds one (invariant 15)."""


def stopped_because(run_id: str) -> str:
    try:
        return (work_dir(run_id) / STOPPED).read_text()
    except OSError:
        return ""


def end(run_id: str, why: str) -> None:
    """The run failed, and why, where nothing else will say so (audit 2, D8). Recorded as an event
    like any other end, so the run's page, the board and a replay agree; what it left elsewhere is
    deleted."""
    from wiener_core.events import EventKind, RunEvent

    from wiener_api.services import projection

    log.error("run %s: %s", run_id, why)
    folder = work_dir(run_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / STOPPED).write_text(why)
    with db.session_scope() as session:
        run = repository.run(session, settings.lab_id, run_id)
        if run is None:
            return
        ref = RunRef(run.id, run.runner)
        projection.append(session, settings.lab_id, run_id, RunEvent(
            run_id=run_id, seq=projection.next_seq(session, settings.lab_id, run_id),
            kind=EventKind.ERROR, at_ms=round(datetime.now(UTC).timestamp() * 1000)))
    if ref.runner != "local":
        clean_remote(ref)


def _claim(run_id: str) -> Run | None:
    """The run, if it waits to be launched and is now ours. **Only a `queued` run is launched, and
    claimed first** (issue 273): arq delivers at least once, so a worker restarted mid-launch
    re-delivers the job, and without this a second Nextflow started in the same work directory.
    The row is locked, read and marked in one short transaction."""
    with db.session_scope() as session:
        run = repository.run(session, settings.lab_id, run_id, lock=True)
        if run is None:
            raise LookupError(f"no run {run_id}")
        if projection.mark_launched(session, settings.lab_id, run_id,
                                    int(time.time() * 1000)) is None:
            log.info("run %s is %s, not queued: already claimed, not launched again",
                     run_id, run.phase)
            return None
        session.flush()
        session.refresh(run)
        session.expunge(run)  # read after this transaction, never written through
        return run


def _checked_pipeline(run: Run) -> None:
    """The pipeline's files are still the ones that were sent."""
    with db.session_scope() as session:
        artifact = repository.artifact(session, settings.lab_id, run.artifact_id)
        arrived = artifact.run_identity or "" if artifact is not None else None
    if arrived is None:
        raise Stopped(f"its pipeline, {run.artifact_id}, is gone")
    try:
        held = run_identity(run.artifact_id)
    except Altered as altered:
        raise Stopped(str(altered)) from None
    if held != arrived and arrived.startswith("run:"):
        raise Stopped(coded("MW0109", "the pipeline's files changed here after it was sent"))


class _Ready(NamedTuple):
    argv: list[str]
    environment: dict[str, str]


def _prepared(run: Run) -> _Ready:
    """The run's folder written and its files delivered. **No row is locked**: an upload can take
    hours, and it held the run's row, so the page and every event waited on it (audit 2, D11)."""
    workdir = work_dir(run.id)
    workdir.mkdir(parents=True, exist_ok=True)
    # Made now rather than left to Nextflow, so a run that publishes nothing has an empty
    # directory rather than none. `/results` can then answer *this run produced no output*
    # instead of 404ing, which reads as *no such run* — absence is absence, and the two
    # absences are different facts.
    results_dir(run.id).mkdir(parents=True, exist_ok=True)
    _checked_pipeline(run)
    stored = params_path(run.id)
    params = json.loads(stored.read_text()) if stored.exists() else {}
    manifest = Manifest.of(workdir) or Manifest()
    files = manifest.data.files if manifest.data is not None else []
    known = None
    if cloud_uris(params):
        from wiener_api import sources as cloud

        known = cloud.of_installation()
    # **Admitted again**, by the checks the submit ran: what was sent may have changed since,
    # and a run is never launched empty or with a file it may not read (review finding 3).
    from wiener_api.services import admission

    refused = admission.admit(admission.AdmissionRequest(
        params=params, artifact_id=run.artifact_id, sources=known, recorded=files,
        roots=[*settings.data_roots, settings.artifact_root / run.artifact_id]
        if settings.data_roots or known is not None else None))
    if refused:
        raise Stopped(refused[0].says())
    try:
        runner = runner_for(run)
    except NoRunner as gone:
        raise Stopped(str(gone)) from None
    shutil.copytree(settings.artifact_root / run.artifact_id, workdir, dirs_exist_ok=True)
    (workdir / "site.config").write_text(site_config(run, runner))
    # Cloud objects reach Nextflow as `Runner.cloud_input` gives them (#651); only a saved
    # direct pipeline's pattern needs keys, in Nextflow's environment (#516).
    read = pattern_sources(params, known) if known is not None else []
    if params:
        # Staged cloud samples are read in place by a pattern over their folder (#516); admission
        # (`PatternsFit`) has just checked that one exists.
        params = patterned(params, known)
        staged = runner.stage(run, params, workdir, known, files)
        stored.write_text(json.dumps(staged.params, indent=2, sort_keys=True))
        manifest.with_places(staged.placement, staged.where).write(workdir)
    argv = runner.wrap(command(run, workdir=str(workdir), has_params=bool(params),
                               runner=runner), run, workdir)
    return _Ready(argv, {**runner.source_environment(read), **runner.environment()})


def launch(run_id: str) -> bool:
    """Copy the artifact somewhere Wiener owns, deliver its files, and start Nextflow. Answers
    whether it launched.

    The artifact is COPIED rather than run in place: a second run of the same artifact must not
    share a working directory with the first, and Wiener owns what it executes — §12.

    **Whatever stops it ends the run with the reason** (audit 2, D8). A failed upload used to
    leave it `queued`, and restarting the service then ran it again, unasked."""
    from wiener_api.runners.store import StoreError

    run = _claim(run_id)
    if run is None:
        return False
    try:
        ready = _prepared(run)
    except Stopped as why:
        end(run_id, str(why))
        return False
    except (StoreError, PlaceClash) as failed:
        end(run_id, coded("MW0111", f"its files could not be delivered: {failed}"))
        return False
    except Exception as broke:  # noqa: BLE001 — any other way out must still end the run
        log.exception("run %s could not be launched", run_id)
        end(run_id, coded("MW0111", f"{type(broke).__name__}: {str(broke)[:300]}"))
        return False

    with db.session_scope() as session:
        # **Cancelled while its files were being delivered**, which is possible now that no lock
        # is held: what was delivered is deleted, and nothing starts.
        row = repository.run(session, settings.lab_id, run_id, lock=True)
        if row is None or row.phase != "launching":
            gone = True
        else:
            # Under the lock, so a cancel either came before this or finds the process.
            gone = False
            try:
                spawned = _spawn(ready.argv, cwd=work_dir(run_id), env=ready.environment)
            except OSError as failed:
                spawned, refused = None, failed
            else:
                # **What was spawned, remembered — Plan 6 phase 1.** Until this line the `Popen`
                # was discarded where it was created, so nothing in Wiener could act on a running
                # pipeline: there was no pid anywhere and `cancel` had nothing to signal.
                row.pid = spawned.pid
                row.pid_started_at = process_started_at(spawned.pid)
                row.pid_host = socket.gethostname()
    if gone:
        log.info("run %s was cancelled before it started", run_id)
        if run.runner != "local":
            clean_remote(RunRef(run.id, run.runner))
        return False
    if spawned is None:
        end(run_id, coded("MW0111", f"Nextflow could not be started: {refused.strerror}"))
        return False
    threading.Thread(target=_watch, args=(run_id, spawned), daemon=True,
                     name=f"watch-{run_id}").start()
    return True


LAST_EVENT_SECONDS = 15.0
"""How long Nextflow's last events may take to arrive after its process has ended."""


def _watch(run_id: str, spawned) -> None:
    code = spawned.wait()
    try:
        head_ended(run_id, code)
    except Exception:  # noqa: BLE001 — a thread has nobody to raise to
        log.exception("run %s: its end could not be recorded", run_id)


def head_ended(run_id: str, code: int, within: float = LAST_EVENT_SECONDS) -> None:
    """Nextflow's process ended. Usually its events have said how; when it died before it could
    say anything, nothing else ever would, and the run read *launching* for good. On a cluster the
    results have come home only now, so what the run measured is read now."""
    from wiener_api.services import projection

    deadline = time.monotonic() + within
    while True:
        with db.session_scope() as session:
            run = repository.run(session, settings.lab_id, run_id)
            if run is None:
                return
            # **Ended is a terminal event**, never a phase: a run the worker gave up on (`lost`)
            # has not ended, and when its Nextflow exits, this is what ends it (audit 4, X6).
            phase, started, ended = (run.phase, run.started_at_ms is not None,
                                     bool(run.terminal_seen))
        if ended or time.monotonic() >= deadline:
            break
        time.sleep(min(0.5, within))
    if not ended:
        end(run_id, coded("MW0112", (
            "Nextflow stopped before it finished" if started
            else "Nextflow stopped before the pipeline started")
            + f" (exit {code}). The run's Console shows what it said last"))
    elif phase == RunPhase.SUCCEEDED:
        with db.session_scope() as session:
            projection.read_measured(session, settings.lab_id, run_id)


def end_interrupted() -> int:
    """Runs whose launch this service did not live to finish: their files were being delivered
    when it stopped, and no process was started. Run when the worker starts. How many."""
    with db.session_scope() as session:
        ids = [run.id for run in repository.unfinished(session, settings.lab_id)
               if run.phase == "launching"
               and (run.pid is None or process_started_at(run.pid) != run.pid_started_at)]
    for run_id in ids:
        end(run_id, coded("MW0111", "the run service restarted while this run was being started; "
                                    "run it again"))
    return len(ids)


class RunRef(NamedTuple):
    """What cleaning needs of a run, kept past its session so no storage call holds a lock."""

    id: str
    runner: str


def fetch_results(run_id: str) -> None:
    """A run's results, copied home again from where it ran, then what it measured read."""
    with db.session_scope() as session:
        run = repository.run(session, settings.lab_id, run_id)
        if run is None:
            return
        session.expunge(run)
    try:
        runner_for(run).fetch_results(run, work_dir(run_id))
    except NoRunner as gone:
        Homecoming(state="incomplete", problem=str(gone)).write(work_dir(run_id))
        return
    from wiener_api.services import projection

    with db.session_scope() as session:
        projection.read_measured(session, settings.lab_id, run_id)


def clean_remote(run: "Run | RunRef") -> None:
    """Delete what a run left on its runner (audit D5). A runner that cannot be built or reached
    is logged, never raised: the local folder is deleted either way, and the bucket's own
    lifecycle rule is the backstop the how-to asks for."""
    from wiener_api.runners.store import StoreError

    try:
        runner_for(run).clean(run)
    except (NoRunner, StoreError) as failed:
        log.warning("run %s: its remote copies were not deleted: %s", run.id, failed)

