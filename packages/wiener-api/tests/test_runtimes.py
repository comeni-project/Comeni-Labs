"""Each place to run says which container runtime it has (audit 5, plan C)."""

import pytest
from comeni_core.runtime import Runtime
from pydantic import ValidationError
from wiener_api.runners.ssh import SshConfig, SshRunner
from wiener_api.services.launcher import command
from wiener_api.settings import Settings, settings
from wiener_places import HOST_KEY, KEY


def _ssh(**over) -> SshRunner:
    return SshRunner(SshConfig(name="lab-hpc", host="login.hpc.example.org", user="ana",
                               host_key=HOST_KEY, private_key=KEY, remote_root="/scratch/ana",
                               scheduler="slurm", **over))


def _profiles(argv: list[str]) -> list[str]:
    return argv[argv.index("-profile") + 1].split(",")


def test_an_unknown_container_runtime_is_refused_at_start(monkeypatch):
    monkeypatch.setenv("WIENER_CONTAINER_PROFILE", "apptainr")
    with pytest.raises(ValidationError):
        Settings()


def test_a_cluster_set_to_singularity_launches_with_that_profile(a_run):
    argv = command(a_run, workdir="/tmp/x", runner=_ssh(runtime="singularity"))
    assert _profiles(argv) == ["singularity"]


def test_a_cluster_without_a_runtime_uses_the_installation_one(a_run, monkeypatch):
    monkeypatch.setattr(settings, "container_profile", Runtime.PODMAN)
    assert _profiles(command(a_run, workdir="/tmp/x", runner=_ssh())) == ["podman"]


def test_this_machine_uses_the_installation_runtime(a_run, monkeypatch):
    monkeypatch.setattr(settings, "container_profile", Runtime.APPTAINER)
    assert _profiles(command(a_run, workdir="/tmp/x")) == ["local", "apptainer"]


def test_a_cluster_refuses_a_runtime_nobody_offers():
    with pytest.raises(ValidationError):
        _ssh(runtime="conda")


def test_the_cloud_runs_docker_whatever_this_machine_uses(monkeypatch):
    from wiener_api.runners import KINDS

    monkeypatch.setattr(settings, "container_profile", Runtime.SINGULARITY)
    for kind in ("awsbatch", "azurebatch"):
        assert KINDS[kind].runner.runtimes == frozenset({Runtime.DOCKER})
        assert "runtime" not in KINDS[kind].fields
    assert "runtime" in KINDS["ssh"].fields


def test_a_pipeline_without_the_runtime_asked_for_is_refused_before_it_is_queued(a_run):
    """A pipeline built before `apptainer` was emitted has no profile for it. It is refused by
    admission, which the start dialog, the pre-flight check and the launch all ask, whatever the
    config's layout (review of audit 5)."""
    from wiener_api.services import admission

    held = settings.artifact_root / a_run.artifact_id
    held.mkdir(parents=True, exist_ok=True)
    (held / "nextflow.config").write_text("profiles {\n  docker {\n  }\n  test { }\n}\n")

    def refused(runtime):
        request = admission.AdmissionRequest.of({}, artifact_id=a_run.artifact_id,
                                                runner=_ssh(runtime=runtime))
        return [r.code for r in admission.admit(request) if r.code == "MW0115"]

    assert refused("apptainer") == ["MW0115"]
    assert refused("docker") == []


def test_a_cloud_run_is_launched_with_docker_whatever_this_machine_uses(a_run, monkeypatch):
    """Read from what the run is given, not from what the kind declares (review of plan C)."""
    from wiener_api.runners import KINDS

    monkeypatch.setattr(settings, "container_profile", Runtime.SINGULARITY)
    for kind in ("awsbatch", "azurebatch"):
        runner = object.__new__(KINDS[kind].runner)
        assert runner.runtime is Runtime.DOCKER
        assert runner.runtime in KINDS[kind].runner.runtimes


def test_a_run_whose_place_was_removed_ends_with_the_place_gone(a_run, monkeypatch):
    """Resolved once, where a missing place ends the run as MW0104, not as an unexpected error
    (review of plan C)."""
    from wiener_api.services import launcher

    def _gone(run):
        raise launcher.NoRunner("[MW0104] the place this run was sent to is gone")

    monkeypatch.setattr(launcher, "runner_for", _gone)
    monkeypatch.setattr(launcher, "_checked_pipeline", lambda run: None)
    with pytest.raises(launcher.Stopped, match="MW0104"):
        launcher._prepared(a_run)


def test_a_runtime_written_with_capitals_or_spaces_is_read(monkeypatch):
    monkeypatch.setenv("WIENER_CONTAINER_PROFILE", " Singularity ")
    assert Settings().container_profile is Runtime.SINGULARITY


def test_resume_asks_for_the_runtime_the_run_started_with(a_run, monkeypatch):
    """A place's runtime changed after a run started: Resume repeats what ran (review of plan C)."""
    from wiener_api import terminal
    from wiener_api.services import launcher

    monkeypatch.setattr(settings, "container_profile", Runtime.DOCKER)
    launcher.record_command(a_run.id, launcher.command(a_run, str(launcher.work_dir(a_run.id))))
    monkeypatch.setattr(settings, "container_profile", Runtime.APPTAINER)
    resumed = terminal.resume_command(a_run.id)
    assert "local,docker" in resumed and "apptainer" not in resumed
