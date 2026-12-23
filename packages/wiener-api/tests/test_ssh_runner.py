"""A cluster over SSH as a Runner (#618): read in place, copy the rest, the head there with a
tunnel home, and a key that never touches disk. No SSH server: stand-in `ssh`, `ssh-agent`,
`ssh-add` and `rsync` scripts record what they were asked."""

import json
import os
import stat
import sys
from types import SimpleNamespace

import pytest
from pydantic import SecretStr, ValidationError
from wiener_api import runners
from wiener_api.runners import ssh_session
from wiener_api.runners.ssh import KEY_ENV, SshConfig, SshRunner
from wiener_files import sent

KEY = ("-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmUAAAAEbm9uZQ"
       "SECRETSECRETSECRET\n-----END OPENSSH PRIVATE KEY-----")
HOST_KEY = "login.hpc.example.org ssh-ed25519 " + "A" * 68
CONFIG = dict(name="lab-hpc", host="login.hpc.example.org", user="ana", host_key=HOST_KEY,
              private_key=KEY, remote_root="/scratch/ana/comeni", scheduler="slurm",
              queue="short", shared_here="/mnt/lab", shared_there="/shared/lab")
RUN = SimpleNamespace(id="0123abcd" + "0" * 24)


def _runner(**over):
    return SshRunner(SshConfig(**{**CONFIG, **over}))


@pytest.mark.parametrize("field,value", [
    ("host", "login; rm -rf /"), ("user", "Ana Root"), ("remote_root", "relative/path"),
    ("remote_root", "/scratch/$(id)"), ("host_key", "login ssh-ed25519 short"),
    ("private_key", "not a key"), ("queue", "short'; x"), ("scheduler", "condor"),
])
def test_a_value_that_could_reach_a_shell_or_a_config_is_refused(field, value):
    with pytest.raises(ValidationError):
        SshConfig(**{**CONFIG, field: value})


def test_a_shared_folder_needs_both_halves():
    with pytest.raises(ValidationError):
        SshConfig(**{**CONFIG, "shared_there": None})


def test_the_scheduler_is_named_and_events_come_through_the_tunnel():
    runner = _runner()
    text = runner.site_config(RUN)
    assert "process.executor = 'slurm'" in text and "process.queue = 'short'" in text
    assert KEY not in text and runner.profile is None and not runner.console_shell
    port = runner.tunnel_port(RUN)
    assert 40000 <= port < 60000 and port == _runner().tunnel_port(RUN)
    assert runner.ingest_url(RUN, "http://wiener-ingest:8099") == f"http://127.0.0.1:{port}"
    assert runner.work_uri(RUN, None) == f"/scratch/ana/comeni/runs/{RUN.id}/work"
    assert runner.environment() == {KEY_ENV: KEY + "\n"}


def _copies(workdir) -> list:
    return json.loads((workdir / "ssh-inputs.json").read_text())


def test_shared_files_are_read_in_place_and_only_the_rest_is_copied(tmp_path):
    workdir = tmp_path / "run"
    workdir.mkdir()
    runner = _runner()
    remote = runner.remote_dir(RUN)
    staged = runner.stage(RUN, {
        "reads": {"stage": [{"sample": "S1", "files": ["/mnt/lab/reads/S1_R1.fq.gz",
                                                        "/mnt/lab/reads/S1_R2.fq.gz"]}]},
        "fasta": "/refs/r64/genome.fa",
        "input": [{"sample": "S1", "fastq_1": "/mnt/lab/reads/S1_R1.fq.gz"}],
        "n": 3,
    }, workdir).params
    assert staged["reads"] == f"{remote}/reads/*_R{{1,2}}.*"
    assert os.readlink(workdir / "reads" / "S1_R1.fq.gz") == "/shared/lab/reads/S1_R1.fq.gz"
    assert staged["fasta"] == f"{remote}/inputs/fasta/genome.fa"
    assert staged["input"] == f"{remote}/input.csv", "named as the cluster sees it"
    sheet = (workdir / "input.csv").read_text().splitlines()
    assert sheet[1] == "S1,/shared/lab/reads/S1_R1.fq.gz"
    assert staged["n"] == 3
    assert _copies(workdir) == [["/refs/r64/genome.fa", "fasta/genome.fa"]]


def test_without_a_shared_folder_every_input_is_copied(tmp_path):
    runner = _runner(shared_here=None, shared_there=None)
    runner.stage(RUN, {"fasta": "/mnt/lab/genome.fa"}, tmp_path)
    assert _copies(tmp_path) == [["/mnt/lab/genome.fa", "fasta/genome.fa"]]


def test_wrap_sends_nextflow_with_the_clusters_paths_and_no_key(tmp_path, monkeypatch):
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "ingest_base_url", "http://wiener-ingest:8099")
    runner = _runner(port=2222)
    argv = ["nextflow", "run", ".", "-c", f"{tmp_path}/site.config",
            "-w", runner.work_uri(RUN, tmp_path),
            "--outdir", f"{tmp_path}/results", "-params-file", f"{tmp_path}/params.json"]
    spawned = runner.wrap(argv, RUN, tmp_path)
    assert spawned == [sys.executable, "-m", "wiener_api.runners.ssh_session", str(tmp_path)]
    session = json.loads((tmp_path / "ssh-session.json").read_text())
    remote = runner.remote_dir(RUN)
    assert session["command"].startswith(f"cd '{remote}' && exec 'nextflow' 'run' '.'")
    assert f"'{remote}/site.config'" in session["command"]
    assert f"'--outdir' '{remote}/results'" in session["command"]
    assert (session["ingest_host"], session["ingest_port"]) == ("wiener-ingest", 8099)
    pinned = (tmp_path / "known_hosts").read_text()
    assert pinned.startswith("[login.hpc.example.org]:2222 ssh-ed25519 ")
    for path in tmp_path.iterdir():
        assert "SECRETSECRET" not in path.read_text(), path


def test_an_ssh_record_becomes_its_runner_through_the_registry():
    built = runners.configured([{**CONFIG, "kind": "ssh", "label": "Lab HPC", "port": 22,
                                 "private_key": SecretStr(KEY), "bucket": ""}])
    assert isinstance(built.runners["lab-hpc"], SshRunner) and built.problems == {}
    assert runners.runner_class("ssh") is SshRunner and not SshRunner.console_shell


# ---- the session, against stand-ins --------------------------------------------------------

STANDIN = '''#!{python}
import json, os, sys
log = os.environ["STANDIN_LOG"]
entry = {{"argv": [os.path.basename(sys.argv[0]), *sys.argv[1:]],
          "stdin": sys.stdin.read() if os.path.basename(sys.argv[0]) == "ssh-add" else ""}}
with open(log, "a") as out:
    out.write(json.dumps(entry) + "\\n")
name = os.path.basename(sys.argv[0])
if name == "ssh-agent" and sys.argv[1:] == ["-s"]:
    print("SSH_AUTH_SOCK=/tmp/agent.sock; export SSH_AUTH_SOCK;\\n"
          "SSH_AGENT_PID=4242; export SSH_AGENT_PID;")
if name == "ssh" and "-tt" in sys.argv:
    sys.exit(int(os.environ.get("STANDIN_NEXTFLOW_EXIT", "0")))
'''


@pytest.fixture
def standins(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("ssh", "ssh-agent", "ssh-add", "rsync"):
        script = bin_dir / name
        script.write_text(STANDIN.format(python=sys.executable))
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("STANDIN_LOG", str(log))
    return lambda: [json.loads(line) for line in log.read_text().splitlines()]


def _prepared(tmp_path, monkeypatch):
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "ingest_base_url", "http://wiener-ingest:8099")
    workdir = tmp_path / "run"
    workdir.mkdir()
    runner = _runner()
    runner.stage(RUN, {"fasta": "/refs/r64/genome.fa"}, workdir)
    runner.wrap(["nextflow", "run", "."], RUN, workdir)
    monkeypatch.setenv(KEY_ENV, KEY)
    return runner, workdir


def test_the_session_sends_runs_and_brings_home_in_order_with_the_key_only_on_stdin(
        tmp_path, monkeypatch, standins):
    runner, workdir = _prepared(tmp_path, monkeypatch)
    assert ssh_session.main(workdir) == 0
    calls = standins()
    names = [c["argv"][0] for c in calls]
    assert names == ["ssh-agent", "ssh-add", "ssh", "rsync", "rsync", "ssh", "rsync", "ssh",
                     "ssh-agent"]
    assert calls[1]["stdin"].strip() == KEY, "the key goes to the agent on stdin"
    remote = runner.remote_dir(RUN)
    send = calls[3]["argv"]
    assert send[-2:] == [f"{workdir}/", f"ana@login.hpc.example.org:{remote}/"]
    assert "results/" in send and "ssh-session.json" in send, "results and the session stay here"
    assert calls[4]["argv"][-2] == "/refs/r64/genome.fa"
    run = calls[5]["argv"]
    port = runner.tunnel_port(RUN)
    assert "-tt" in run and f"{port}:wiener-ingest:8099" in run
    assert "ExitOnForwardFailure=yes" in run
    assert "StrictHostKeyChecking=yes" in run and f"UserKnownHostsFile={workdir}/known_hosts" in run
    assert calls[6]["argv"][-2:] == [f"ana@login.hpc.example.org:{remote}/results/",
                                     f"{workdir}/results/"]
    assert "find -L results" in calls[7]["argv"][-1], "what was published is asked for"
    assert calls[8]["argv"][1:] == ["-k"], "the agent is stopped"
    for call in calls:
        assert not any("SECRETSECRET" in arg for arg in call["argv"]), call
    assert KEY_ENV not in os.environ


def test_nextflows_exit_code_is_the_sessions_and_the_agent_stops_anyway(tmp_path, monkeypatch,
                                                                        standins):
    _, workdir = _prepared(tmp_path, monkeypatch)
    monkeypatch.setenv("STANDIN_NEXTFLOW_EXIT", "1")
    assert ssh_session.main(workdir) == 1
    assert standins()[-1]["argv"] == ["ssh-agent", "-k"]


def test_a_launched_ssh_run_spawns_the_session_with_the_key_in_its_environment_only(
        a_run, session, tmp_path, monkeypatch):
    from wiener_api.services import launcher
    from wiener_api.settings import settings

    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    session.commit()
    runner = _runner()
    monkeypatch.setattr(launcher, "runner_for", lambda run, *_: runner)
    seen = {}
    monkeypatch.setattr(launcher, "_spawn", lambda argv, cwd, env=None: seen.update(
        argv=argv, env=env) or SimpleNamespace(pid=os.getpid()))
    assert launcher.launch(a_run.id)
    assert seen["argv"][1:3] == ["-m", "wiener_api.runners.ssh_session"]
    assert seen["env"][KEY_ENV].startswith("-----BEGIN")
    workdir = launcher.work_dir(a_run.id)
    tunnel = f"http://127.0.0.1:{runner.tunnel_port(a_run)}/events/"
    assert tunnel in (workdir / "site.config").read_text()
    for path in [p for p in workdir.rglob("*") if p.is_file()]:
        assert b"SECRETSECRET" not in path.read_bytes(), path


def test_the_runner_says_what_it_reads_in_place():
    runner = _runner()
    assert runner.reads_in_place("/mnt/lab/reads/S1_R1.fq.gz")
    assert not runner.reads_in_place("/refs/r64/genome.fa")
    assert runner.summary() == "ana@login.hpc.example.org · Slurm"


def _cloud(monkeypatch):
    """One S3 source standing in, its objects in memory (`test_sources` builds the same)."""
    from wiener_api import sources
    from wiener_api.runners.store import MemoryStore

    built = sources.configured([{
        "name": "lab-bucket", "kind": "s3", "region": "eu-west-1", "bucket": "lab-data",
        "prefix": "runs", "access_key_id": "AKIAIOSFODNN7EXAMPLE",
        "secret_access_key": SecretStr("S3SECRETS3SECRETS3SECRET")}])
    store = MemoryStore("s3://lab-data/runs")
    store.objects = {"2026/S1_R1.fq.gz": b"@r1\n", "2026/S1_R2.fq.gz": b"@r2\n"}
    built.sources["lab-bucket"].store = store
    monkeypatch.setattr(sources, "of_installation", lambda: built)
    return built


def test_a_cluster_reads_a_sheets_cloud_cells_through_links_and_copies_none(tmp_path,
                                                                            monkeypatch):
    """#652: the cells reach the cluster as signed links, so nothing is rsynced for them."""
    built = _cloud(monkeypatch)
    runner = _runner()
    runner.stage(RUN, {"input": [{"sample": "S1",
                                  "reads_1": "s3://lab-data/runs/2026/S1_R1.fq.gz",
                                  "reads_2": "s3://lab-data/runs/2026/S1_R2.fq.gz"}]},
                 tmp_path, built)
    sheet = (tmp_path / "input.csv").read_text()
    assert sheet.count("https://memory.invalid/") == 2 and "s3://" not in sheet
    assert _copies(tmp_path) == []


def test_a_launched_cloud_run_on_a_cluster_sends_no_cloud_key(a_run, session, tmp_path,
                                                              monkeypatch):
    """Audit D3 on a cluster: the session's environment holds the SSH key alone; no cloud key
    is in it, in the run's folder, or in what is copied."""
    from wiener_api.services import launcher
    from wiener_api.settings import settings

    _cloud(monkeypatch)
    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "work")
    (settings.artifact_root / a_run.artifact_id / "modules").mkdir(parents=True)
    sent(a_run, {"input": [{
        "sample": "S1", "reads_1": "s3://lab-data/runs/2026/S1_R1.fq.gz",
        "reads_2": "s3://lab-data/runs/2026/S1_R2.fq.gz"}]})
    session.commit()
    runner = _runner()
    monkeypatch.setattr(launcher, "runner_for", lambda run, *_: runner)
    seen = {}
    monkeypatch.setattr(launcher, "_spawn", lambda argv, cwd, env=None: seen.update(
        env=env) or SimpleNamespace(pid=os.getpid()))
    assert launcher.launch(a_run.id)
    assert set(seen["env"]) == {KEY_ENV}
    workdir = launcher.work_dir(a_run.id)
    assert json.loads((workdir / "ssh-inputs.json").read_text()) == []
    for path in [p for p in workdir.rglob("*") if p.is_file()]:
        assert b"S3SECRET" not in path.read_bytes(), path
