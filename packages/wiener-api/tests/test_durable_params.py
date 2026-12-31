"""A queued run survives losing Redis: its parameters are on disk in its own directory (#273).

Part H spec §4. No table holds them (invariant 15); the job carries the run id only, and a run
still `queued` when the worker starts is queued again — `launch`'s claim makes that safe.
"""

import asyncio
import json

import wiener_rows
from wiener_api import repository
from wiener_api.services import launcher
from wiener_api.settings import settings
from wiener_files import sent

PARAMS = {"input": "/data/sheet.csv", "fasta": "/refs/g.fa"}


def _submit(client, a_bundle, params):
    stored = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    return client.post("/api/runs", json={"artifact_id": stored["artifact_id"],
                                          "params": params, "executor": "local"})


def test_submit_writes_the_parameters_beside_the_run_and_sends_nothing_to_redis(client, a_bundle,
                                                                              session):
    """The run queue in Postgres: the row is the queue, so submitting is one transaction and no
    Redis call. A refused enqueue used to leave the run waiting for ever (the AWS walk)."""
    answer = _submit(client, a_bundle, PARAMS)
    run_id = answer.json()["run_id"]
    assert json.loads(launcher.params_path(run_id).read_text()) == PARAMS
    assert client.queued == []
    assert repository.run(session, settings.lab_id, run_id).phase == "queued"


def test_a_failed_write_leaves_no_queued_run(client, a_bundle, monkeypatch, session):
    def refuse(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(launcher, "write_params", refuse)
    answer = _submit(client, a_bundle, PARAMS)
    assert answer.status_code == 507
    assert "MW0101" in answer.json()["detail"]
    assert repository.runs(session, settings.lab_id) == []
    assert client.queued == []


def test_the_worker_s_loop_claims_a_queued_run_and_launches_it(session, monkeypatch, tmp_path):
    """What replaces the launch job: the worker fills its slots from the run table."""
    from wiener_api import worker

    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    queued = wiener_rows.a_run(session, phase="queued")
    wiener_rows.a_run(session, phase="running")
    launched = []
    monkeypatch.setattr(launcher, "launch_claimed", lambda run: launched.append(run.id) or True)

    async def fill():
        slots: set = set()
        started = await worker.fill_slots(slots)
        await asyncio.gather(*slots)
        return started

    assert asyncio.run(fill()) == 1
    assert launched == [queued.id]
    session.expire_all()
    assert repository.run(session, settings.lab_id, queued.id).phase == "launching"


def test_a_full_worker_claims_nothing_more(session, monkeypatch):
    from wiener_api import worker

    wiener_rows.a_run(session, phase="queued")
    busy = {object() for _ in range(worker.LAUNCH_SLOTS)}
    assert asyncio.run(worker.fill_slots(busy)) == 0
    assert repository.runs(session, settings.lab_id)[0].phase == "queued"


def test_launch_reads_the_parameters_from_the_run_s_directory(a_run, session, tmp_path,
                                                             monkeypatch):
    """The other half: what submit wrote is what Nextflow is handed."""
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    (settings.artifact_root / a_run.artifact_id).mkdir(parents=True)
    sent(a_run, {"fasta": "/refs/g.fa"})
    spawned = []
    monkeypatch.setattr(launcher, "_spawn",
                        lambda argv, cwd, env=None:
                        spawned.append(argv) or type("P", (), {"pid": 1})())
    monkeypatch.setattr(launcher, "process_started_at", lambda pid: None)
    assert launcher.launch(a_run.id)
    argv = spawned[0]
    assert argv[argv.index("-params-file") + 1].endswith(f"{a_run.id}/params.json")
    assert json.loads(launcher.params_path(a_run.id).read_text())["fasta"] == "/refs/g.fa"


def test_the_worker_starts_its_claim_loop_when_it_starts(session, monkeypatch, tmp_path):
    """The hook arq runs, not the function alone: a loop nothing starts launches nothing."""
    from wiener_api import worker

    monkeypatch.setattr(settings, "work_root", tmp_path / "work")

    async def quiet(ctx):
        return None

    looping = []

    async def loop(ctx):
        looping.append(True)

    monkeypatch.setattr(worker, "warn_about_the_pairing", quiet)
    monkeypatch.setattr(worker, "claim_loop", loop)
    idle = type("Idle", (), {"async_run": quiet})
    monkeypatch.setattr(worker, "control_worker", lambda redis: idle())
    monkeypatch.setattr(worker, "keep_present", lambda redis: quiet(None))

    async def start():
        ctx = {"redis": None}
        await worker.WorkerSettings.on_startup(ctx)
        await asyncio.sleep(0)
        await ctx["claiming"]

    asyncio.run(start())
    assert looping == [True]


def _declaring(a_run, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    artifact = settings.artifact_root / a_run.artifact_id
    artifact.mkdir(parents=True)
    (artifact / "nextflow.config").write_text("params {\n    input = null\n}\n")
    spawned = []
    monkeypatch.setattr(launcher, "_spawn",
                        lambda argv, cwd, env=None:
                        spawned.append(argv) or type("P", (), {"pid": 1})())
    monkeypatch.setattr(launcher, "process_started_at", lambda pid: None)
    return spawned


def test_a_run_whose_parameters_are_gone_fails_instead_of_launching_empty(a_run, session,
                                                                           tmp_path, monkeypatch):
    """Review finding 3: a declared input with nothing to fill it is a failed run, said so."""
    spawned = _declaring(a_run, tmp_path, monkeypatch)
    assert launcher.launch(a_run.id) is False
    assert spawned == []
    session.expire_all()
    run = repository.run(session, settings.lab_id, a_run.id)
    assert run.phase == "failed" and run.ended_at is not None
