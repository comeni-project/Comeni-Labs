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
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from comeni_core.diagnostics import coded
from wiener_core.state import RunPhase

from wiener_api import db, repository
from wiener_api.models import Run
from wiener_api.runners.base import Runner
from wiener_api.runners.local import LocalRunner
from wiener_api.services.artifacts import Altered, declared_holes, run_identity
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


def _looks_like_a_path(text: str) -> bool:
    """A value that could reach a file outside the run: absolute, a URL, a home path, or one that
    climbs (`..`). A word, a number or a media type (`text/plain`) is not one, and a plain
    relative name stays inside the run's own folder, where Nextflow starts."""
    return (text.startswith(("/", "~", "file:")) or "://" in text
            or ".." in text.replace("\\", "/").split("/"))


def _paths(value: object) -> list[str]:
    """Every path a parameter's value names: a string, a list of strings, a samplesheet's cells,
    a stage's files (every one of which is a path)."""
    if isinstance(value, str):
        return [value] if _looks_like_a_path(value) else []
    if isinstance(value, dict) and isinstance(value.get("stage"), list):
        return [f for s in value["stage"] for f in s.get("files", []) if isinstance(f, str)]
    if isinstance(value, list):
        return [p for item in value for p in _paths(item)]
    if isinstance(value, dict):
        return [p for item in value.values() for p in _paths(item)]
    return []


def cloud_uris(params: dict[str, object]) -> list[str]:
    """Every cloud object a run's parameters name (`s3://`, `az://`), each once, sorted."""
    return sorted({p for value in params.values() for p in _paths(value)
                   if p.startswith(("s3://", "az://"))})


def staged_cloud(params: dict[str, object]) -> dict[str, list[dict]]:
    """Parameters whose staged samples are cloud objects (#516), by name."""
    return {name: value["stage"] for name, value in params.items()
            if isinstance(value, dict) and isinstance(value.get("stage"), list)
            and any(isinstance(f, str) and f.startswith(("s3://", "az://"))
                    for s in value["stage"] for f in s.get("files", []))}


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
        out[name] = {"pattern": pattern}
    return out, ""


def pattern_sources(params: dict[str, object], known) -> list:
    """The sources a saved direct pipeline's staged cloud samples are read from by pattern:
    the only reading that needs a place with the keys (`Runner.reads_pattern`), each once."""
    uris = cloud_uris({name: [f for s in samples for f in s.get("files", [])]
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
    """The paths in `params` a run may not read (#508): anything not resolving inside one of
    `roots`. **Only absolute paths are read at all**: a relative one would resolve against
    whichever folder Nextflow runs in, and a URL against a remote store, so both are refused; a
    `file://` URL is checked as the path it names. A link is followed before the check, so one
    cannot lead out. **A cloud object is read only from a configured source** (#516): `owned`
    says whether a URI is in one; every other URL is refused."""
    resolved = [pathlib.Path(r).resolve() for r in roots]
    outside = []
    for value in params.values():
        for path in _paths(value):
            if owned is not None and path.startswith(("s3://", "az://")) and owned(path):
                continue
            local = path[len("file://"):] if path.startswith("file://") else path
            if "://" in local or not local.startswith("/") or local.startswith("~"):
                outside.append(path)
                continue
            target = pathlib.Path(local).resolve()
            if not any(target.is_relative_to(root) for root in resolved):
                outside.append(path)
    return outside


def _materialise_tables(params: dict[str, object], workdir: pathlib.Path,
                        runner: Runner | None = None, run: Run | None = None,
                        known=None) -> dict[str, object]:
    """Turn a submitted samplesheet into a CSV in the workdir, and point the param at it.

    ═══ WHY WIENER WRITES IT AND MENDEL NEVER SEES IT ════════════════════════════════════════

    A samplesheet is a table of sample identifiers and paths — **data**. Mendel emits a pipeline
    that *references* `params.input` and never receives one (invariant 15); Wiener is the half
    that launches runs and is allowed to hold run data, which is the whole reason the two are
    separate services.

    **Written into the workdir, never into a table** (invariant 15,
    `docs/design/invariants.md`): no table holds a samplesheet. The workdir is transient by
    nature and is deleted with the run, which is the right lifetime for the one artefact that
    names a laboratory's files.

    A `str` value is passed through unchanged — that is a path the laboratory already has, and
    a person who wants to point at their own samplesheet still can. The browser's table editor
    is a convenience over this, not a gate in front of it.
    """
    return (runner or LocalRunner()).stage(run, params, workdir, known)


def launch(run_id: str) -> bool:
    """Copy the artifact somewhere Wiener owns, write the site config, and start Nextflow.
    Answers whether it launched.

    The artifact is COPIED rather than run in place: a second run of the same artifact must not
    share a working directory with the first, and Wiener owns what it executes — §12.

    **Only a `queued` run is launched, and claimed first** (issue 273). arq delivers at least
    once, so a worker restarted mid-launch re-delivers this job; without the claim a second
    Nextflow started in the same work directory. The row is locked, the phase read, and
    `launching` written in one transaction, so a redelivery waits on the lock and then finds the
    run claimed. A run claimed already is skipped, not failed: failing would make arq retry.

    **The cloud is read before the row is locked**: one byte of each source the run names
    (`unreadable`), a network call, held out of the transaction as `RunRef` keeps cleaning's.
    """
    early = params_path(run_id)
    named = json.loads(early.read_text()) if early.exists() else {}
    known = None
    unread = ""
    if cloud_uris(named):
        from wiener_api import sources as cloud

        known = cloud.of_installation()
        unread = unreadable(named, known)
    with db.session_scope() as session:
        run = repository.run(session, settings.lab_id, run_id, lock=True)
        if run is None:
            raise LookupError(f"no run {run_id}")
        if run.phase != "queued":
            log.info("run %s is %s, not queued: already claimed, not launched again",
                     run_id, run.phase)
            return False
        run.phase = "launching"
        artifact = repository.artifact(session, settings.lab_id, run.artifact_id)
        if artifact is None:
            raise LookupError(f"run {run_id} names artifact {run.artifact_id}, which is gone")

        workdir = work_dir(run_id)
        workdir.mkdir(parents=True, exist_ok=True)
        # Made now rather than left to Nextflow, so a run that publishes nothing has an empty
        # directory rather than none. `/results` can then answer *this run produced no output*
        # instead of 404ing, which reads as *no such run* — absence is absence, and the two
        # absences are different facts.
        results_dir(run_id).mkdir(parents=True, exist_ok=True)
        stored = params_path(run_id)
        params = json.loads(stored.read_text()) if stored.exists() else {}
        if not params and declared_holes(artifact.id):
            # **Failed, said so, never launched empty** (review finding 3): a declared input
            # with nothing to fill it would run with every one of them null. An observation
            # written on the row, as the heartbeat writes `lost`; no event will come.
            log.error(coded("MW0102", f"run {run_id} has no parameters to launch with"))
            run.phase = RunPhase.FAILED
            run.ended_at = datetime.now(UTC)
            return False
        # **Again, now that it is about to run**: the folder may have changed since it arrived.
        try:
            arrived = artifact.run_identity or ""
            if run_identity(artifact.id) != arrived and arrived.startswith("run:"):
                raise Altered(coded("MW0109", "the pipeline's files changed here after it was "
                                              "sent"))
        except Altered as altered:
            log.error(str(altered))
            run.phase = RunPhase.FAILED
            run.ended_at = datetime.now(UTC)
            return False
        shutil.copytree(settings.artifact_root / artifact.id, workdir, dirs_exist_ok=True)
        try:
            runner = runner_for(run)
        except NoRunner as gone:
            log.error(str(gone))
            run.phase = RunPhase.FAILED
            run.ended_at = datetime.now(UTC)
            return False
        (workdir / "site.config").write_text(site_config(run, runner))
        # Cloud objects reach Nextflow as `Runner.cloud_input` gives them (#651); only a saved
        # direct pipeline's pattern needs keys, in Nextflow's environment (#516).
        read = pattern_sources(params, known) if known is not None else []
        if unread:
            log.error(coded("MW0106", f"run {run_id}: {unread}"))
            run.phase = RunPhase.FAILED
            run.ended_at = datetime.now(UTC)
            return False
        if params:
            # Staged cloud samples are read in place by a pattern over their folder (#516); the
            # submit checked that one exists, so a failure now is a folder that changed since.
            if staged_cloud(params):
                params, why = cloud_patterns(params, known)
                if why:
                    log.error(coded("MW0108", f"run {run_id}: {why}"))
                    run.phase = RunPhase.FAILED
                    run.ended_at = datetime.now(UTC)
                    return False
            params = _materialise_tables(params, workdir, runner, run, known)
            stored.write_text(json.dumps(params, indent=2, sort_keys=True))
        argv = runner.wrap(command(run, workdir=str(workdir), has_params=bool(params),
                                   runner=runner), run, workdir)

    spawned = _spawn(argv, cwd=workdir, env={**runner.source_environment(read),
                                             **runner.environment()})

    # **What was spawned, remembered — Plan 6 phase 1.** Until this line the `Popen` was
    # discarded where it was created, so nothing in Wiener could act on a running pipeline:
    # there was no pid anywhere and `cancel` had nothing to signal.
    #
    # **Recorded after the spawn and in its own transaction**, because the first one is closed
    # by then — and because a pid written before the process exists would name nothing if the
    # spawn threw.
    with db.session_scope() as session:
        run = repository.run(session, settings.lab_id, run_id)
        if run is not None:
            run.pid = spawned.pid
            run.pid_started_at = process_started_at(spawned.pid)
            run.pid_host = socket.gethostname()
    return True


class RunRef(NamedTuple):
    """What cleaning needs of a run, kept past its session so no storage call holds a lock."""

    id: str
    runner: str


def clean_remote(run: "Run | RunRef") -> None:
    """Delete what a run left on its runner (audit D5). A runner that cannot be built or reached
    is logged, never raised: the local folder is deleted either way, and the bucket's own
    lifecycle rule is the backstop the how-to asks for."""
    from wiener_api.runners.store import StoreError

    try:
        runner_for(run).clean(run)
    except (NoRunner, StoreError) as failed:
        log.warning("run %s: its remote copies were not deleted: %s", run.id, failed)

