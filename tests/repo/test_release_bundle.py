"""The install bundle a release attaches: generated from the Compose files, complete on its own."""

import os
import shutil
import subprocess
import sys

import pytest
import yaml
from support.paths import ROOT

sys.path.insert(0, str(ROOT / "tools"))
import release_bundle  # noqa: E402

VERSION = "9.9.9"


@pytest.fixture(scope="module")
def config():
    if shutil.which("docker") is None:
        pytest.fail("the bundle is generated with `docker compose config`")
    return release_bundle.production_config()


@pytest.fixture(scope="module")
def bundle(config, tmp_path_factory):
    return release_bundle.write(VERSION, tmp_path_factory.mktemp("dist"), config)


@pytest.fixture(scope="module")
def compose(bundle):
    return yaml.safe_load((bundle / "compose.yml").read_text())


def test_every_production_service_is_in_the_bundle_or_left_out_with_a_reason(config, compose):
    expected = set(config["services"]) - set(release_bundle.DEV_ONLY)
    assert expected and set(compose["services"]) == expected
    assert all(release_bundle.DEV_ONLY.values())


def test_no_volume_or_network_carries_a_fixed_name(compose):
    """`docker compose config` writes the checkout's project into every name
    (`comeni-labs_comeni-pg`). Kept, an install would share the checkout's database volume and
    network: a smoke run attached a second PostgreSQL to a developer's data folder that way.
    Each install must get its own, scoped by its project."""
    for kind in ("volumes", "networks"):
        for key, spec in (compose.get(kind) or {}).items():
            spec = spec or {}
            assert spec.get("external") or "name" not in spec, f"{kind}.{key} is named {spec}"


def test_nothing_is_built_and_nothing_is_named(compose):
    for name, service in compose["services"].items():
        assert "build" not in service, name
        assert "container_name" not in service, name


def test_the_built_services_run_the_published_images_at_this_version(config, compose):
    built = [n for n, s in config["services"].items()
             if "build" in s and n not in release_bundle.DEV_ONLY]
    assert built
    for name in built:
        image = compose["services"][name]["image"]
        repo = release_bundle.WEB_IMAGE if name == "web" else release_bundle.PYTHON_IMAGE
        assert image == f"{repo}:${{COMENI_VERSION}}", name


def test_the_bundle_mounts_nothing_from_a_checkout(bundle, compose):
    seen = 0
    for name, service in compose["services"].items():
        for volume in service.get("volumes", []):
            if volume.get("type") != "bind":
                continue
            seen += 1
            source = volume["source"]
            if source.startswith("./"):
                assert (bundle / source).exists(), f"{name} mounts {source}, not in the bundle"
            else:
                assert source == "/var/run/docker.sock" or source.startswith("${COMENI_"), \
                    f"{name} mounts {source}"
    assert seen


def test_run_folders_and_data_roots_are_the_same_path_inside_and_outside(compose):
    """Wiener starts each step as a sibling container through the host's Docker."""
    worker = compose["services"]["wiener-worker"]
    same = [v for v in worker["volumes"] if v["source"].startswith("${COMENI_")]
    assert len(same) >= 3
    for volume in same:
        assert volume["source"] == volume["target"]
        assert volume["type"] == "bind", "a host folder, not a named volume"


def test_every_required_secret_is_left_empty_for_install_to_fill(bundle, compose):
    required = release_bundle.required(compose["services"])
    assert "POSTGRES_ADMIN_PASSWORD" in required and "WIENER_API_TOKEN" in required
    example = (bundle / ".env.example").read_text().splitlines()
    for name in required:
        assert f"{name}=" in example, name
    assert " ".join(required) in (bundle / "install.sh").read_text()


def test_the_bundle_is_a_valid_compose_project(bundle):
    env = (bundle / ".env.example").read_text().replace("COMENI_HOME=", "COMENI_HOME=/tmp/x")
    for name in release_bundle.required(yaml.safe_load((bundle / "compose.yml").read_text())
                                        ["services"]):
        env = env.replace(f"{name}=\n", f"{name}=s3cret\n")
    (bundle / ".env").write_text(env)
    try:
        # A clean environment: a variable set in the caller's (as `make` sets this checkout's
        # .env) would win over the bundle's .env and hide what the bundle itself says.
        clean = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_HOST") if k in os.environ}
        done = subprocess.run(["docker", "compose", "config", "--quiet"], cwd=bundle,
                              capture_output=True, text=True, env=clean)
    finally:
        (bundle / ".env").unlink()
    assert done.returncode == 0, done.stderr


# ── install.sh, against a stand-in docker that records what it was asked ──────────────────


@pytest.fixture
def installable(bundle, tmp_path):
    copy = tmp_path / "bundle"
    shutil.copytree(bundle, copy)
    fake = tmp_path / "bin"
    fake.mkdir()
    log = tmp_path / "docker.log"
    # A stand-in docker: records each call; answers `info`, the Compose version and the data
    # folder the way a working machine does, unless the test sets FAKE_* to break one of them.
    (fake / "docker").write_text(f'''#!/bin/sh
echo "$@" >> {log}
case "$*" in
  "info --format {{{{.DockerRootDir}}}}") echo "{tmp_path}" ;;
  info*) [ -z "$FAKE_NO_DAEMON" ] || {{ echo "permission denied" >&2; exit 1; }} ;;
  "compose version --short") echo "${{FAKE_COMPOSE:-2.30.0}}" ;;
  compose\ up*) [ -z "$FAKE_UP_FAILS" ] || {{ echo "$FAKE_UP_FAILS" >&2; exit 1; }} ;;
esac
''')
    (fake / "docker").chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    env.pop("COMENI_HOME", None)
    return copy, env, log


def _install(copy, env, **extra):
    return subprocess.run(["sh", str(copy / "install.sh")], cwd=copy, env={**env, **extra},
                          capture_output=True, text=True)


def test_install_writes_env_once_makes_the_folders_and_starts(installable, tmp_path):
    copy, env, log = installable
    home = tmp_path / "home"
    done = _install(copy, env, COMENI_HOME=str(home))
    assert done.returncode == 0, done.stderr
    written = (copy / ".env").read_text()
    assert f"COMENI_HOME={home}" in written
    assert f"DOCKER_UID={os.getuid()}" in written
    for line in written.splitlines():
        if line.startswith(("POSTGRES_ADMIN_PASSWORD=", "WIENER_API_TOKEN=")):
            assert len(line.split("=", 1)[1]) >= 32, line
    assert (home / "wiener" / "work").is_dir() and (home / "workspace").is_dir()
    assert "compose up -d --pull missing --wait --wait-timeout 600" in log.read_text()
    assert "[3/3]" in done.stdout and "Comeni is ready" in done.stdout
    assert oct(os.stat(copy / ".env").st_mode)[-3:] == "600"

    again = _install(copy, env, COMENI_HOME="/elsewhere")
    assert again.returncode == 0, again.stderr
    assert (copy / ".env").read_text() == written, "a second run must not rewrite .env"


def test_install_names_the_port_compose_will_use(installable, tmp_path):
    """A port set in the shell wins over .env for Compose, so the message must say that one."""
    copy, env, _ = installable
    done = _install(copy, env, COMENI_HOME=str(tmp_path / "home"), WEB_HOST_PORT="18080")
    assert done.returncode == 0, done.stderr
    assert "http://localhost:18080/" in done.stdout


def test_install_refuses_a_relative_home(installable):
    copy, env, log = installable
    done = _install(copy, env, COMENI_HOME="relative/path")
    assert done.returncode == 2
    assert "absolute" in done.stderr
    assert not (copy / ".env").exists()
    calls = log.read_text().splitlines() if log.exists() else []
    assert not any(call.startswith("compose up") for call in calls)


def test_the_smoke_script_is_executable_as_committed():
    """The release workflow runs `tools/release_smoke.sh` directly: git must record it as
    executable, or the smoke job fails with permission denied."""
    done = subprocess.run(["git", "ls-files", "-s", "tools/release_smoke.sh"], cwd=ROOT,
                          capture_output=True, text=True, check=True)
    assert done.stdout.startswith("100755 "), done.stdout


# ── the smoke test's readiness check ───────────────────────────────────────────────────────

import json  # noqa: E402

import release_ready  # noqa: E402

UP = [
    {"Service": "api", "State": "running", "Health": "healthy"},
    {"Service": "mendel-worker", "State": "running", "Health": ""},
    {"Service": "postgres", "State": "running", "Health": "healthy"},
]


@pytest.mark.parametrize("text", [
    "\n".join(json.dumps(r) for r in UP),   # one object per line (current Compose)
    json.dumps(UP),                         # one list (older Compose)
])
def test_a_project_with_everything_up_is_ready(text):
    assert release_ready.not_ready(release_ready.rows(text)) == []


@pytest.mark.parametrize("row, said", [
    ({"Service": "api", "State": "running", "Health": "starting"}, "api: running starting"),
    ({"Service": "api", "State": "running", "Health": "unhealthy"}, "api: running unhealthy"),
    ({"Service": "web", "State": "exited", "Health": ""}, "web: exited"),
])
def test_a_service_not_up_is_named(row, said):
    assert release_ready.not_ready(release_ready.rows(json.dumps([*UP, row]))) == [said]


def test_no_services_is_not_ready():
    assert release_ready.not_ready(release_ready.rows("")) == ["no services"]


def test_the_check_runs_as_the_smoke_script_runs_it():
    """As a program fed on stdin, the way `release_smoke.sh` calls it."""
    script = str(ROOT / "tools" / "release_ready.py")
    ready = subprocess.run([sys.executable, "-I", script], input=json.dumps(UP),
                           capture_output=True, text=True)
    assert ready.returncode == 0, ready.stderr
    starting = [*UP, {"Service": "web", "State": "running", "Health": "starting"}]
    waiting = subprocess.run([sys.executable, "-I", script], input=json.dumps(starting),
                             capture_output=True, text=True)
    assert waiting.returncode == 1 and "web: running starting" in waiting.stdout


def test_install_says_what_to_do_when_docker_is_not_reachable(installable, tmp_path):
    copy, env, _ = installable
    done = _install(copy, env, COMENI_HOME=str(tmp_path / "home"), FAKE_NO_DAEMON="1")
    assert done.returncode == 2
    assert "docker group" in done.stderr and "[1/3]" in done.stdout


def test_install_refuses_a_compose_too_old_for_it(installable, tmp_path):
    copy, env, _ = installable
    done = _install(copy, env, COMENI_HOME=str(tmp_path / "home"), FAKE_COMPOSE="2.20.2")
    assert done.returncode == 2 and "2.24.4" in done.stderr


def test_install_explains_a_port_already_taken(installable, tmp_path):
    copy, env, _ = installable
    done = _install(copy, env, COMENI_HOME=str(tmp_path / "home"),
                    FAKE_UP_FAILS="Bind for 0.0.0.0:80 failed: port is already allocated")
    assert done.returncode == 1
    assert "WEB_HOST_PORT" in done.stderr


def test_install_shows_what_failed_when_comeni_does_not_come_up(installable, tmp_path):
    copy, env, log = installable
    done = _install(copy, env, COMENI_HOME=str(tmp_path / "home"),
                    FAKE_UP_FAILS="dependency failed to start: container api is unhealthy")
    assert done.returncode == 1
    assert "docker compose logs" in done.stderr
    assert "compose ps --all" in log.read_text()
