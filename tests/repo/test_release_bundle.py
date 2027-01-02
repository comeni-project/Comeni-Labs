"""The install bundle a release attaches: generated from the Compose files, complete on its own."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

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


def test_every_service_rotates_its_logs(compose):
    """Docker keeps container logs forever by default: a lab's disk would fill with them."""
    for name, service in compose["services"].items():
        logging = service.get("logging") or {}
        assert logging.get("driver") == "json-file", name
        options = logging.get("options", {})
        assert options.get("max-size") and options.get("max-file"), name


def test_the_web_port_listens_on_this_machine_only_by_default(bundle):
    """Comeni has no accounts and its runs control the host's Docker: open to the network only
    when the person asks (`comeni start --share`)."""
    example = (bundle / "settings.example").read_text().splitlines()
    assert "WEB_BIND_ADDRESS=127.0.0.1" in example


def test_the_docker_socket_is_a_setting(compose):
    """Rootless Docker puts the socket elsewhere; the services mount whichever one is in use."""
    worker = compose["services"]["wiener-worker"]
    sockets = [v for v in worker["volumes"] if v.get("target") == "/var/run/docker.sock"]
    assert sockets and sockets[0]["source"] == "${DOCKER_SOCKET:-/var/run/docker.sock}"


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
        if name == "web":
            assert image == f"{release_bundle.WEB_IMAGE}:${{COMENI_VERSION}}", name
        else:
            # `comeni start --maintainer` points COMENI_SERVER_IMAGE at the forge image.
            server = f"${{COMENI_SERVER_IMAGE:-{release_bundle.PYTHON_IMAGE}}}"
            assert image == f"{server}:${{COMENI_VERSION}}", name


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
                assert source.startswith(("${COMENI_", "${DOCKER_SOCKET")), \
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
    example = (bundle / "settings.example").read_text().splitlines()
    for name in required:
        assert f"{name}=" in example, name
    assert " ".join(required) in (bundle / "comeni").read_text()


def test_the_bundle_is_a_valid_compose_project(bundle):
    env = (bundle / "settings.example").read_text().replace("COMENI_HOME=", "COMENI_HOME=/tmp/x")
    env += f"COMENI_VERSION={VERSION}\n"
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


# ── ./comeni, against a stand-in docker that records what it was asked ──────────────────────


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
[ -z "${{COMENI_HOME:-}}" ] || echo "$COMENI_HOME" >> {log}.home
case "$*" in
  "volume inspect "*) for v in $FAKE_VOLUMES; do [ "$v" = "$3" ] && exit 0; done; exit 1 ;;
  *" exec -T postgres pg_dump "*) [ -z "$FAKE_DUMP_FAILS" ] || exit 1
                                  eval "last=\\${{$#}}"; echo "dump of $last" ;;
  *" exec -T postgres psql "*) echo "0123abcd" ;;
  *" exec -T postgres pg_restore "*) cat >> {log}.restored ;;
  *" run --rm --no-deps --entrypoint cat postgres "*) echo "${{FAKE_PG_VERSION:-17}}" ;;
  *" stop"*) i=0; while [ $i -lt 20 ]; do echo " Container x-$i Stopped"; i=$((i+1)); done ;;
  "info --format {{{{.DockerRootDir}}}}") echo "{tmp_path}" ;;
  "info --format {{{{.MemTotal}}}}") echo "${{FAKE_MEM:-17179869184}}" ;;
  "info --format {{{{.Architecture}}}}") echo "${{FAKE_ARCH:-x86_64}}" ;;
  info*) [ -z "$FAKE_NO_DAEMON" ] || {{ echo "permission denied" >&2; exit 1; }} ;;
  "context inspect --format"*) echo "${{FAKE_SOCKET:-unix:///var/run/docker.sock}}" ;;
  "compose version --short") echo "${{FAKE_COMPOSE:-2.30.0}}" ;;
  *" exec -T postgres pg_dumpall"*) echo "-- a dump of every database" ;;
  "image inspect"*) [ -z "$FAKE_NO_IMAGES" ] || exit 1 ;;
  *" pull "*) i=0; while [ $i -lt 200 ]; do echo " layer$i Extracting 22B"; i=$((i+1)); done
              [ -z "$FAKE_PULL_FAILS" ] || {{ echo "$FAKE_PULL_FAILS" >&2; exit 1; }} ;;
  *" down"*) i=0; while [ $i -lt 50 ]; do echo " Container x-$i Removed"; i=$((i+1)); done ;;
  "volume rm "*) echo "$3" >> {log}.removed ;;
  *" exec -T ollama ollama pull "*) i=0
      while [ $i -lt 30 ]; do echo " pulling layer $i"; i=$((i+1)); done ;;
  *" up "*) i=0; while [ $i -lt 50 ]; do echo " Container x-$i Healthy"; i=$((i+1)); done
            [ -z "$FAKE_UP_FAILS" ] || {{ echo "$FAKE_UP_FAILS" >&2; exit 1; }} ;;
esac
''')
    (fake / "docker").chmod(0o755)
    user = tmp_path / "user"
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}", "HOME": str(user),
           "XDG_CONFIG_HOME": str(user / ".config")}
    for name in ("COMENI_HOME", "WEB_HOST_PORT"):
        env.pop(name, None)
    return copy, env, log


def _comeni(copy, env, *args, **extra):
    return subprocess.run(["sh", str(copy / "comeni"), *args], cwd=copy, env={**env, **extra},
                          capture_output=True, text=True)


def test_start_keeps_settings_with_the_data_and_says_how_to_use_it(installable):
    copy, env, log = installable
    done = _comeni(copy, env, "start")
    assert done.returncode == 0, done.stderr
    home = Path(env["HOME"]) / "comeni"
    settings = home / "settings.env"
    written = settings.read_text()
    assert f"COMENI_HOME={home}" in written and f"DOCKER_UID={os.getuid()}" in written
    for line in written.splitlines():
        if line.startswith(("POSTGRES_ADMIN_PASSWORD=", "WIENER_API_TOKEN=")):
            assert len(line.split("=", 1)[1]) >= 32, line
    assert oct(os.stat(settings).st_mode)[-3:] == "600"
    assert (home / "wiener" / "work").is_dir() and (home / "workspace").is_dir()
    assert not (copy / ".env").exists(), "nothing for a person to find in the bundle"
    up = [c for c in log.read_text().splitlines() if " up " in f" {c} "]
    assert up and f"--env-file {settings}" in up[-1] and "--wait" in up[-1]
    assert ".env" not in done.stdout
    assert "./comeni help" in done.stdout and f"Comeni Labs {VERSION} is ready" in done.stdout


def test_a_new_bundle_finds_the_settings_and_runs_its_own_version(installable, bundle,
                                                                  tmp_path):
    """An upgrade: a later bundle, run from another folder, reuses the data and the passwords
    and asks for its own images, with nothing copied by hand."""
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    settings = Path(env["HOME"]) / "comeni" / "settings.env"
    first = settings.read_text()
    later = tmp_path / "later"
    shutil.copytree(bundle, later)
    script = (later / "comeni").read_text().replace(f'VERSION="{VERSION}"', 'VERSION="9.9.10"')
    (later / "comeni").write_text(script)
    done = _comeni(later, env, "start")
    assert done.returncode == 0, done.stderr
    assert settings.read_text() == first, "the settings are reused, not rewritten"
    assert "COMENI_VERSION=9.9.10" in log.read_text().splitlines()[-1] or \
        "9.9.10" in done.stdout


def test_a_password_a_later_release_needs_is_added(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    settings = Path(env["HOME"]) / "comeni" / "settings.env"
    settings.write_text("\n".join(line for line in settings.read_text().splitlines()
                                  if not line.startswith("WIENER_API_TOKEN=")) + "\n")
    assert _comeni(copy, env, "start").returncode == 0
    [token] = [line for line in settings.read_text().splitlines()
               if line.startswith("WIENER_API_TOKEN=")]
    assert len(token.split("=", 1)[1]) >= 32


def test_stop_logs_and_status_need_no_compose(installable):
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    for command, expected in (("stop", " stop"), ("status", " ps"), ("logs", " logs")):
        done = _comeni(copy, env, command)
        assert done.returncode == 0, done.stderr
        assert expected in log.read_text().splitlines()[-1], command


def test_a_chosen_folder_is_remembered(installable, tmp_path):
    copy, env, _ = installable
    chosen = tmp_path / "srv" / "comeni"
    assert _comeni(copy, env, "start", COMENI_HOME=str(chosen)).returncode == 0
    assert (chosen / "settings.env").is_file()
    done = _comeni(copy, env, "status")
    assert done.returncode == 0, done.stderr
    assert not (Path(env["HOME"]) / "comeni").exists()


def test_start_names_the_port_compose_will_use(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", WEB_HOST_PORT="18080")
    assert done.returncode == 0, done.stderr
    assert "http://localhost:18080/" in done.stdout


def test_start_refuses_a_relative_folder(installable):
    copy, env, log = installable
    done = _comeni(copy, env, "start", COMENI_HOME="relative/path")
    assert done.returncode == 2 and "absolute" in done.stderr
    calls = log.read_text().splitlines() if log.exists() else []
    assert not any(" up " in f" {c} " for c in calls)


def test_the_smoke_script_is_executable_as_committed():
    """The release workflow runs `tools/release_smoke.sh` directly: git must record it as
    executable, or the smoke job fails with permission denied."""
    done = subprocess.run(["git", "ls-files", "-s", "tools/release_smoke.sh"], cwd=ROOT,
                          capture_output=True, text=True, check=True)
    assert done.stdout.startswith("100755 "), done.stdout


# ── the smoke test's readiness check ───────────────────────────────────────────────────────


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


def test_start_says_what_to_do_when_docker_is_not_reachable(installable, tmp_path):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_NO_DAEMON="1")
    assert done.returncode == 2
    assert "docker group" in done.stderr


def test_start_refuses_a_compose_too_old_for_it(installable, tmp_path):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_COMPOSE="2.20.2")
    assert done.returncode == 2 and "2.24.4" in done.stderr


def test_start_explains_a_port_already_taken(installable, tmp_path):
    copy, env, _ = installable
    done = _comeni(copy, env, "start",
                   FAKE_UP_FAILS="Bind for 0.0.0.0:80 failed: port is already allocated")
    assert done.returncode == 1
    assert "./comeni start --port" in done.stderr


def test_a_port_given_once_is_kept(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", "--port", "8080")
    assert done.returncode == 0, done.stderr
    assert "http://localhost:8080/" in done.stdout
    again = _comeni(copy, env, "start")
    assert "http://localhost:8080/" in again.stdout


def test_start_shows_what_failed_when_comeni_does_not_come_up(installable, tmp_path):
    copy, env, log = installable
    done = _comeni(copy, env, "start",
                   FAKE_UP_FAILS="dependency failed to start: container api is unhealthy")
    assert done.returncode == 1
    assert "./comeni logs" in done.stderr
    assert " ps --all" in log.read_text()


# ── what a lab meets after the first start ───────────────────────────────────────────────


def _settings(env) -> dict:
    path = Path(env["HOME"]) / "comeni" / "settings.env"
    return dict(line.split("=", 1) for line in path.read_text().splitlines()
                if "=" in line and not line.startswith("#"))


def test_data_elsewhere_is_given_once_and_kept(installable, tmp_path):
    copy, env, _ = installable
    data = tmp_path / "sequencing"
    data.mkdir()
    done = _comeni(copy, env, "start", "--data", str(data))
    assert done.returncode == 0, done.stderr
    assert _settings(env)["COMENI_DATA_ROOT"] == str(data)
    assert str(data) in done.stdout


def test_data_that_is_not_a_folder_is_refused(installable, tmp_path):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", "--data", str(tmp_path / "missing"))
    assert done.returncode == 2 and "folder" in done.stderr


def test_it_listens_on_this_machine_unless_shared(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _settings(env)["WEB_BIND_ADDRESS"] == "127.0.0.1"
    shared = _comeni(copy, env, "start", "--share")
    assert shared.returncode == 0, shared.stderr
    assert _settings(env)["WEB_BIND_ADDRESS"] == "0.0.0.0"
    assert "anyone" in shared.stdout.lower()
    assert _comeni(copy, env, "start", "--private").returncode == 0
    assert _settings(env)["WEB_BIND_ADDRESS"] == "127.0.0.1"


def test_the_success_message_says_where_to_set_up_a_model(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start")
    assert "Settings" in done.stdout and "model" in done.stdout


def test_a_rootless_docker_socket_is_used(installable, tmp_path):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_SOCKET=f"unix://{tmp_path}/docker.sock")
    assert done.returncode == 0, done.stderr
    assert _settings(env)["DOCKER_SOCKET"] == f"{tmp_path}/docker.sock"


def test_too_little_memory_is_refused(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_MEM=str(2 * 1024 ** 3))
    assert done.returncode == 2 and "memory" in done.stderr.lower()


def test_an_unsupported_machine_is_refused(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_ARCH="armv7l")
    assert done.returncode == 2 and "armv7l" in done.stderr


def test_a_download_failure_is_explained(installable):
    copy, env, _ = installable
    offline = "Get https://ghcr.io/v2/: dial tcp: lookup ghcr.io: no such host"
    done = _comeni(copy, env, "start", FAKE_NO_IMAGES="1", FAKE_PULL_FAILS=offline)
    assert done.returncode == 1 and "internet" in done.stderr.lower()


def test_backup_writes_an_archive_in_the_folder(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = _comeni(copy, env, "backup")
    assert done.returncode == 0, done.stderr
    [made] = list((Path(env["HOME"]) / "comeni" / "backups").glob("*.tar.gz"))
    assert _archive(made)[".backup/database/mendel.dump"] == b"dump of mendel\n"


def test_an_upgrade_backs_up_before_the_database_migrates(installable, bundle, tmp_path):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    later = tmp_path / "later"
    shutil.copytree(bundle, later)
    (later / "comeni").write_text((later / "comeni").read_text()
                                  .replace(f'VERSION="{VERSION}"', 'VERSION="9.10.0"'))
    done = _comeni(later, env, "start")
    assert done.returncode == 0, done.stderr
    backups = Path(env["HOME"]) / "comeni" / "backups"
    assert list(backups.glob(f"*{VERSION}*before-upgrade.tar.gz"))
    assert (Path(env["HOME"]) / "comeni" / "version").read_text().strip() == "9.10.0"


def test_an_older_release_is_refused_on_a_newer_database(installable, bundle, tmp_path):
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    older = tmp_path / "older"
    shutil.copytree(bundle, older)
    (older / "comeni").write_text((older / "comeni").read_text()
                                  .replace(f'VERSION="{VERSION}"', 'VERSION="9.8.0"'))
    before = log.read_text()
    done = _comeni(older, env, "start")
    assert done.returncode == 2 and "older" in done.stderr
    assert not any(" up " in f" {c} " for c in log.read_text()[len(before):].splitlines())


def test_doctor_reports_without_secrets(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = _comeni(copy, env, "doctor")
    assert done.returncode == 0, done.stderr
    assert VERSION in done.stdout and "Compose" in done.stdout
    services = yaml.safe_load((copy / "compose.yml").read_text())["services"]
    secrets = release_bundle.required(services)
    assert secrets
    for name in secrets:
        assert _settings(env)[name] not in done.stdout, f"{name} reached the report"


def test_uninstall_keeps_the_data_unless_asked(installable):
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = _comeni(copy, env, "uninstall")
    assert done.returncode == 0, done.stderr
    assert (Path(env["HOME"]) / "comeni" / "settings.env").exists()
    [down] = [c for c in log.read_text().splitlines() if " down" in f" {c}"]
    assert "--volumes" not in down and "--rmi" not in down, "the database and others' images stay"


def test_deleting_the_data_needs_the_word_typed(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    refused = subprocess.run(["sh", str(copy / "comeni"), "uninstall", "--delete-data"], cwd=copy,
                             env=env, input="no\n", capture_output=True, text=True)
    assert refused.returncode != 0
    assert (Path(env["HOME"]) / "comeni").exists()
    done = subprocess.run(["sh", str(copy / "comeni"), "uninstall", "--delete-data"], cwd=copy,
                          env=env, input="DELETE\n", capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert not (Path(env["HOME"]) / "comeni").exists()


# ── the one-line installer: curl -fsSL …/releases/latest/download/install.sh | sh ─────────


@pytest.fixture
def release(bundle, tmp_path):
    """A release as GitHub serves it, in a folder: v<version>/comeni-<version>.tar.gz and
    SHA256SUMS, plus the installer the release attaches."""
    import hashlib
    import tarfile

    served = tmp_path / "served" / f"v{VERSION}"
    served.mkdir(parents=True)
    archive = served / f"comeni-{VERSION}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(bundle, arcname=bundle.name)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (served / "SHA256SUMS").write_text(f"{digest}  bundle/comeni-{VERSION}.tar.gz\n")
    installer = bundle.parent / "install.sh"
    assert installer.is_file(), "the release's installer is generated beside the bundle"
    return served.parent, installer


def _run_installer(installer, env, base, *args, script=None):
    script = script if script is not None else installer.read_text()
    return subprocess.run(["sh", "-s", "--", *args], input=script, text=True,
                          capture_output=True, env={**env, "COMENI_DOWNLOAD_BASE": f"file://{base}"})


def test_the_installer_installs_and_starts(installable, release):
    _, env, log = installable
    base, installer = release
    local_bin = Path(env["HOME"]) / ".local" / "bin"
    local_bin.mkdir(parents=True)
    env = {**env, "PATH": f"{local_bin}:{env['PATH']}"}
    done = _run_installer(installer, env, base)
    assert done.returncode == 0, done.stderr
    home = Path(env["HOME"]) / "comeni"
    assert (home / "releases" / f"comeni-{VERSION}" / "comeni").is_file()
    assert (local_bin / "comeni").is_file(), "a `comeni` command on the PATH"
    assert any(" up " in f" {c} " for c in log.read_text().splitlines())
    assert "comeni help" in done.stdout and "./comeni" not in done.stdout


def test_the_installer_passes_start_options_through(installable, release, tmp_path):
    _, env, _ = installable
    base, installer = release
    data = tmp_path / "sequencing"
    data.mkdir()
    done = _run_installer(installer, env, base, "--data", str(data), "--port", "8080")
    assert done.returncode == 0, done.stderr
    assert _settings(env)["COMENI_DATA_ROOT"] == str(data)
    assert "http://localhost:8080/" in done.stdout


def test_a_download_that_does_not_match_its_checksum_is_refused(installable, release):
    _, env, log = installable
    base, installer = release
    sums = base / f"v{VERSION}" / "SHA256SUMS"
    sums.write_text("0" * 64 + f"  bundle/comeni-{VERSION}.tar.gz\n")
    done = _run_installer(installer, env, base)
    assert done.returncode != 0 and "checksum" in done.stderr.lower()
    assert not (Path(env["HOME"]) / "comeni" / "releases").exists()
    assert not log.exists() or " up " not in log.read_text()


def test_a_half_downloaded_installer_runs_nothing(installable, release):
    """The body is one function called on the last line: a cut-off download defines nothing
    whole and calls nothing."""
    _, env, log = installable
    base, installer = release
    text = installer.read_text()
    _run_installer(installer, env, base, script=text[: len(text) // 2])
    assert not (Path(env["HOME"]) / "comeni").exists()
    assert not log.exists()


def test_the_installer_installs_a_chosen_version(installable, release):
    _, env, _ = installable
    base, installer = release
    done = _run_installer(installer, env, base, "--version", "8.8.8")
    assert done.returncode != 0
    assert "8.8.8" in done.stderr


# ── a `comeni` command in every new terminal ───────────────────────────────────────────────

MARKER = "# Added by the Comeni installer"


@pytest.mark.parametrize("shell, profile", [
    ("/bin/zsh", ".zshrc"),
    ("/bin/bash", ".bashrc"),       # Linux; macOS uses .bash_profile
    ("/bin/dash", ".profile"),
])
def test_the_installer_puts_comeni_on_the_path_once(installable, release, shell, profile):
    _, env, _ = installable
    base, installer = release
    env = {**env, "SHELL": shell}
    user = Path(env["HOME"])
    first = _run_installer(installer, env, base)
    assert first.returncode == 0, first.stderr
    assert (user / ".local" / "bin" / "comeni").is_file()
    text = (user / profile).read_text()
    assert text.count(MARKER) == 1 and 'export PATH="$HOME/.local/bin:$PATH"' in text
    assert "new terminal" in first.stdout and "comeni" in first.stdout
    again = _run_installer(installer, env, base)
    assert again.returncode == 0, again.stderr
    assert (user / profile).read_text().count(MARKER) == 1, "never twice"


def test_a_path_already_holding_local_bin_is_left_alone(installable, release):
    _, env, _ = installable
    base, installer = release
    local_bin = Path(env["HOME"]) / ".local" / "bin"
    local_bin.mkdir(parents=True)
    env = {**env, "SHELL": "/bin/zsh", "PATH": f"{local_bin}:{env['PATH']}"}
    assert _run_installer(installer, env, base).returncode == 0
    assert not (Path(env["HOME"]) / ".zshrc").exists()


def test_the_path_is_not_touched_when_asked_not_to(installable, release):
    _, env, _ = installable
    base, installer = release
    env = {**env, "SHELL": "/bin/zsh", "COMENI_NO_MODIFY_PATH": "1"}
    done = _run_installer(installer, env, base)
    assert done.returncode == 0, done.stderr
    assert not (Path(env["HOME"]) / ".zshrc").exists()
    assert ".local/bin" in done.stdout, "it says what to add instead"


def test_uninstall_removes_the_command_and_deleting_data_removes_the_path_line(installable,
                                                                              release):
    _, env, _ = installable
    base, installer = release
    env = {**env, "SHELL": "/bin/zsh"}
    user = Path(env["HOME"])
    assert _run_installer(installer, env, base).returncode == 0
    launcher = user / ".local" / "bin" / "comeni"
    script = str(user / "comeni" / "comeni")
    kept = subprocess.run(["sh", script, "uninstall"], env=env, capture_output=True, text=True)
    assert kept.returncode == 0, kept.stderr
    assert not launcher.exists()
    assert MARKER in (user / ".zshrc").read_text(), "the line stays while the data does"
    assert _run_installer(installer, env, base).returncode == 0
    gone = subprocess.run(["sh", script, "uninstall", "--delete-data"], env=env,
                          input="DELETE\n", capture_output=True, text=True)
    assert gone.returncode == 0, gone.stderr
    assert MARKER not in (user / ".zshrc").read_text()
    assert 'export PATH="$HOME/.local/bin:$PATH"' not in (user / ".zshrc").read_text()


def test_the_smoke_run_installs_with_the_release_installer(installable, release, tmp_path):
    """The release check goes through install.sh, the way a person installs: download,
    checksum, unpack, the comeni command, start. Against the stand-in Docker the services never
    report healthy, so it stops at the deadline, after the install has run."""
    _, env, log = installable
    _, installer = release
    done = subprocess.run(["sh", str(ROOT / "tools" / "release_smoke.sh"), str(installer.parent),
                           VERSION, "0"], env=env, capture_output=True, text=True, timeout=120)
    assert "Verified the download" in done.stdout, done.stderr
    assert f"Comeni Labs {VERSION} is ready" in done.stdout
    assert done.returncode == 1 and "not healthy" in done.stderr
    assert any(" down" in f" {c}" and "--volumes" in c for c in log.read_text().splitlines()), \
        "it removes what it started"
    assert not (Path(env["HOME"]) / ".local").exists(), "nothing written into the caller's home"


# ── calm output: one line per step; Compose's own output goes to a log ─────────────────────

NOISE = ("Extracting 22B", "Container x-")


def _lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def test_a_first_start_is_a_few_lines(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_NO_IMAGES="1")
    assert done.returncode == 0, done.stderr
    assert not any(n in done.stdout + done.stderr for n in NOISE), "Compose's progress on screen"
    assert len(_lines(done.stdout)) <= 12, done.stdout
    for said in ("Download", f"Comeni Labs {VERSION} is ready", "http://localhost/", "Settings",
                 "./comeni stop", "./comeni start", "./comeni uninstall",
                 "./comeni help"):
        assert said in done.stdout, said


def test_compose_output_is_kept_in_a_log(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start", FAKE_NO_IMAGES="1").returncode == 0
    logs = sorted((Path(env["HOME"]) / "comeni" / "logs").glob("*.log"))
    assert logs
    text = logs[-1].read_text()
    assert all(n in text for n in NOISE)


def test_images_already_here_are_not_downloaded_again(installable):
    copy, env, log = installable
    done = _comeni(copy, env, "start")
    assert done.returncode == 0, done.stderr
    assert "Download" not in done.stdout
    assert not any(" pull" in f" {c}" for c in log.read_text().splitlines())


def test_a_failure_says_the_fix_and_where_the_log_is(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_UP_FAILS="dependency failed to start")
    assert done.returncode == 1
    assert not any(n in done.stdout + done.stderr for n in NOISE)
    assert str(Path(env["HOME"]) / "comeni" / "logs") in done.stderr
    assert "./comeni doctor" in done.stderr


def test_stop_is_one_line(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = _comeni(copy, env, "stop")
    assert done.returncode == 0, done.stderr
    assert len(_lines(done.stdout)) == 1, done.stdout


def test_the_whole_install_is_a_short_screen(installable, release):
    _, env, _ = installable
    base, installer = release
    done = _run_installer(installer, {**env, "SHELL": "/bin/zsh", "FAKE_NO_IMAGES": "1"}, base)
    assert done.returncode == 0, done.stderr
    assert not any(n in done.stdout + done.stderr for n in NOISE)
    assert len(_lines(done.stdout)) <= 15, done.stdout


def test_deleting_the_data_removes_a_locked_registry_layer(installable):
    """Registry layers are kept read-only so nobody edits one by accident; deleting the data
    must still remove them (0.1.0's uninstall stopped at `rm: Permission denied`)."""
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    home = Path(env["HOME"]) / "comeni"
    layer = home / "registries" / "v1" / "layer"
    layer.mkdir(parents=True)
    (layer / "registry.yml").write_text("name: x\n")
    (layer / "registry.yml").chmod(0o444)
    layer.chmod(0o555)
    done = subprocess.run(["sh", str(copy / "comeni"), "uninstall", "--delete-data"], cwd=copy,
                          env=env, input="DELETE\n", capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert not home.exists()


def test_uninstall_is_a_few_lines(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = subprocess.run(["sh", str(copy / "comeni"), "uninstall", "--delete-data"], cwd=copy,
                          env=env, input="DELETE\n", capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "Container x-" not in done.stdout + done.stderr
    assert len(_lines(done.stdout + done.stderr)) <= 6, done.stdout + done.stderr


# ── the Docker-only launcher (ops/release/launch.sh, the comeni-labs image's entry point) ──


@pytest.fixture
def launcher(installable, bundle, tmp_path):
    """The launcher as the image runs it, against the stand-in docker: a socket file, a
    mounted Comeni folder, the bundle where the image keeps it."""
    import socket

    _, env, log = installable
    sock = tmp_path / "docker.sock"
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(sock))
    home = tmp_path / "mounted" / "comeni"
    home.mkdir(parents=True)
    env = {**env, "COMENI_LAUNCHER_VERSION": VERSION, "COMENI_LAUNCHER_BUNDLE": str(bundle),
           "COMENI_LAUNCHER_SOCKET": str(sock), "COMENI_HOME": str(home)}
    yield env, home, log
    server.close()


def _launch(env, *args, **extra):
    return subprocess.run(["sh", str(ROOT / "ops" / "release" / "launch.sh"), *args],
                          env={**env, **extra}, capture_output=True, text=True, input="")


def test_the_launcher_installs_like_the_installer_and_starts(launcher):
    env, home, log = launcher
    done = _launch(env)
    assert done.returncode == 0, done.stderr
    assert (home / "releases" / f"comeni-{VERSION}" / "compose.yml").is_file()
    assert any(" up " in f" {c} " for c in log.read_text().splitlines())
    assert f"Comeni Labs {VERSION} is ready" in done.stdout
    assert f"{home}/comeni stop" in done.stdout, "the next commands go through ~/comeni/comeni"


def test_the_launcher_leaves_a_command_that_runs_it_again(launcher):
    env, home, log = launcher
    assert _launch(env).returncode == 0
    wrapper = home / "comeni"
    text = wrapper.read_text()
    assert f"ghcr.io/comeni-project/comeni-labs:{VERSION}" in text
    ran = subprocess.run(["sh", str(wrapper), "status"], env=env, capture_output=True, text=True)
    assert ran.returncode == 0, ran.stderr
    last = log.read_text().splitlines()[-1]
    assert last.startswith("run --rm") and last.endswith(f"comeni-labs:{VERSION} status")
    assert f"-v {home}:{home}" in last and "/var/run/docker.sock:/var/run/docker.sock" in last


def test_the_launcher_passes_commands_through(launcher):
    env, _, log = launcher
    assert _launch(env).returncode == 0
    done = _launch(env, "stop")
    assert done.returncode == 0, done.stderr
    assert " stop" in f" {log.read_text().splitlines()[-1]}"


def test_the_launcher_says_how_to_run_it_without_the_socket(launcher, tmp_path):
    env, _, log = launcher
    done = _launch(env, COMENI_LAUNCHER_SOCKET=str(tmp_path / "missing.sock"))
    assert done.returncode == 2
    assert "-v /var/run/docker.sock:/var/run/docker.sock" in done.stderr
    assert not log.exists()


def test_the_launcher_says_how_to_run_it_without_the_folder(launcher, tmp_path):
    env, _, _ = launcher
    unset = _launch({k: v for k, v in env.items() if k != "COMENI_HOME"})
    assert unset.returncode == 2 and 'COMENI_HOME="$HOME/comeni"' in unset.stderr
    unmounted = _launch(env, COMENI_HOME=str(tmp_path / "not-mounted"))
    assert unmounted.returncode == 2 and "same path" in unmounted.stderr


def test_deleting_the_data_through_the_launcher_empties_the_mounted_folder(launcher):
    """Inside the launcher the folder is a mount point; it cannot go, its contents can."""
    env, home, _ = launcher
    assert _launch(env).returncode == 0
    home.parent.chmod(0o555)   # the mount point's parent: the folder itself cannot be removed
    try:
        done = subprocess.run(["sh", str(ROOT / "ops" / "release" / "launch.sh"), "uninstall",
                               "--delete-data"], env=env, input="DELETE\n",
                              capture_output=True, text=True)
    finally:
        home.parent.chmod(0o755)
    assert done.returncode == 0, done.stderr
    assert home.is_dir() and not any(home.iterdir())


def test_the_launcher_writes_a_folder_outside_a_home_in_full(launcher):
    """`~/` only for a folder in a person's home: /srv/comeni (or a temporary folder) is not."""
    env, home, _ = launcher
    done = _launch(env)
    assert done.returncode == 0, done.stderr
    assert "~/" not in done.stdout, done.stdout
    assert f"Settings kept in {home}" in done.stdout


# ── data safety (docs/superpowers/plans/2026-12-30-data-safety.md) ───────────────────────

import tarfile  # noqa: E402


def _home(env) -> Path:
    return Path(env["HOME"]) / "comeni"


def _typed(copy, env, word, *args):
    return subprocess.run(["sh", str(copy / "comeni"), *args], cwd=copy, env=env,
                          input=f"{word}\n", capture_output=True, text=True)


def test_the_secrets_key_is_generated_so_model_keys_can_be_saved(installable):
    """Without it the app asks for a .env edit to store a model key (audit 2026-12-30, #1)."""
    from cryptography.fernet import Fernet

    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    key = _settings(env)["COMENI_SETTINGS_KEY"]
    Fernet(key.encode())   # raises unless a valid Fernet key
    assert _comeni(copy, env, "start").returncode == 0
    assert _settings(env)["COMENI_SETTINGS_KEY"] == key, "kept across starts"


def test_each_install_gets_its_own_project(installable):
    """A second folder on the machine must not take over the first one's database (#2)."""
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _settings(env)["COMPOSE_PROJECT_NAME"] == "comeni"
    other = {**env, "COMENI_HOME": str(Path(env["HOME"]) / "second"),
             "FAKE_VOLUMES": "comeni_comeni-pg"}
    assert _comeni(copy, other, "start").returncode == 0
    second = dict(line.split("=", 1) for line in
                  (Path(env["HOME"]) / "second" / "settings.env").read_text().splitlines()
                  if "=" in line and not line.startswith("#"))
    assert second["COMPOSE_PROJECT_NAME"].startswith("comeni-")
    assert f"-p {second['COMPOSE_PROJECT_NAME']} " in log.read_text()


def test_an_install_from_before_project_names_keeps_comeni(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    path = _home(env) / "settings.env"
    path.write_text("".join(line + "\n" for line in path.read_text().splitlines()
                            if not line.startswith("COMPOSE_PROJECT_NAME=")))
    assert _comeni(copy, {**env, "FAKE_VOLUMES": "comeni_comeni-pg"}, "start").returncode == 0
    assert _settings(env)["COMPOSE_PROJECT_NAME"] == "comeni", "its own database, not a new one"


def test_deleting_the_data_keeps_the_persons_own_data(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    (_home(env) / "data" / "s_R1.fq.gz").write_text("reads")
    (_home(env) / "references" / "genome.fa").write_text(">chr1")
    done = _typed(copy, env, "DELETE", "uninstall", "--delete-data")
    assert done.returncode == 0, done.stderr
    assert (_home(env) / "data" / "s_R1.fq.gz").exists()
    assert (_home(env) / "references" / "genome.fa").exists()
    assert not (_home(env) / "settings.env").exists() and not (_home(env) / "drafts").exists()
    assert "data" in done.stdout


def test_deleting_the_data_stops_at_something_comeni_did_not_make(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    (_home(env) / "thesis.docx").write_text("years of work")
    done = _typed(copy, env, "DELETE", "uninstall", "--delete-data")
    assert done.returncode != 0 and "thesis.docx" in done.stderr
    assert (_home(env) / "thesis.docx").exists() and (_home(env) / "settings.env").exists()


def test_a_moved_folder_is_used_from_then_on(installable):
    """`COMENI_HOME=/new comeni start` once; plain starts afterwards use the new place (#4)."""
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    moved = Path(env["HOME"]) / "moved"
    shutil.move(str(_home(env)), str(moved))
    assert _comeni(copy, {**env, "COMENI_HOME": str(moved)}, "start").returncode == 0
    home_log = Path(f"{log}.home")
    home_log.write_text("")
    pointer = Path(env["XDG_CONFIG_HOME"]) / "comeni" / "home"
    assert pointer.read_text().strip() == str(moved)
    assert _comeni(copy, env, "start").returncode == 0
    used = set(home_log.read_text().split())
    assert used == {str(moved)}, used
    settings = (moved / "settings.env").read_text()
    assert f"COMENI_HOME={moved}\n" in settings


def test_the_comeni_command_finds_its_release_next_to_itself(installable, release):
    _, env, _ = installable
    base, installer = release
    assert _run_installer(installer, env, base).returncode == 0
    text = (_home(env) / "comeni").read_text()
    assert '$(dirname "$0")' in text and str(_home(env)) not in text


def test_stop_stops_and_takes_no_options(installable):
    """Removing the containers left the database prunable; --volumes deleted it (#6)."""
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "stop").returncode == 0
    last = log.read_text().splitlines()[-1]
    assert last.endswith(" stop") and " down" not in f" {last}"
    refused = _comeni(copy, env, "stop", "--volumes")
    assert refused.returncode == 2
    assert "--volumes" not in log.read_text().splitlines()[-1]


def _archive(path: Path) -> dict[str, bytes]:
    with tarfile.open(path) as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}


def test_a_backup_holds_what_a_new_machine_needs(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    (_home(env) / "drafts" / "d1").mkdir()
    (_home(env) / "drafts" / "d1" / "pipeline.yml").write_text("kept")
    (_home(env) / "wiener" / "artifacts" / "r1.zip").parent.mkdir(parents=True, exist_ok=True)
    (_home(env) / "wiener" / "artifacts" / "r1.zip").write_text("ran")
    (_home(env) / "wiener" / "work" / "big.bam").parent.mkdir(parents=True, exist_ok=True)
    (_home(env) / "wiener" / "work" / "big.bam").write_text("results")
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    assert oct(made.stat().st_mode & 0o777) == "0o600"
    files = _archive(made)
    names = set(files)
    for needed in (".backup/database/mendel.dump", ".backup/database/wiener.dump",
                   ".backup/manifest", "settings.env", "drafts/d1/pipeline.yml",
                   "wiener/artifacts/r1.zip"):
        assert needed in names, needed
    assert "wiener/work/big.bam" not in names, "results only when asked"
    manifest = files[".backup/manifest"].decode()
    assert VERSION in manifest and "mendel.dump" in manifest


def test_a_backup_leaves_out_a_registry_release_still_downloading(installable):
    """The worker follows registry releases into `registries/`, a new one arriving as a hidden
    `.<tag>.partial` folder renamed when whole. Archived as one folder while that happened, tar
    stopped with *file changed as we read it* and the backup failed (the 0.1.6 release's smoke
    install, the moment v0.9.3 came out). Finished releases are kept; one still arriving is not."""
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    registries = _home(env) / "registries"
    (registries / "v0.9.2").mkdir(parents=True, exist_ok=True)
    (registries / "v0.9.2" / "layer.yml").write_text("whole")
    (registries / ".v0.9.3.partial").mkdir()
    (registries / ".v0.9.3.partial" / "layer.yml").write_text("arriving")
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    names = set(_archive(made))
    assert "registries/v0.9.2/layer.yml" in names
    assert not any(".partial" in name for name in names)
    # Restore still finds the registries in it, though only their releases are archived.
    (registries / "v0.9.2" / "layer.yml").write_text("changed since")
    done = _typed(copy, env, "RESTORE", "restore", str(made), "--replace")
    assert done.returncode == 0, done.stdout + done.stderr
    assert (registries / "v0.9.2" / "layer.yml").read_text() == "whole"


def test_a_backup_can_include_results_and_go_elsewhere(installable, tmp_path):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    (_home(env) / "wiener" / "work" / "big.bam").parent.mkdir(parents=True, exist_ok=True)
    (_home(env) / "wiener" / "work" / "big.bam").write_text("results")
    away = tmp_path / "usb"
    away.mkdir()
    done = _comeni(copy, env, "backup", "--with-results", "--to", str(away))
    assert done.returncode == 0, done.stderr
    [made] = list(away.glob("*.tar.gz"))
    assert any(n.endswith("wiener/work/big.bam") for n in _archive(made))


def test_a_failed_backup_says_so_and_keeps_the_last_good_one(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    before = sorted((_home(env) / "backups").iterdir())
    done = _comeni(copy, env, "backup", FAKE_DUMP_FAILS="1")
    assert done.returncode != 0 and "ok" not in done.stdout.lower().split()
    assert sorted((_home(env) / "backups").iterdir()) == before, "nothing half-made, nothing lost"


def test_manual_backups_never_push_out_the_one_taken_before_an_upgrade(installable, bundle,
                                                                       tmp_path):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    later = tmp_path / "later"
    shutil.copytree(bundle, later)
    (later / "comeni").write_text((later / "comeni").read_text()
                                  .replace(f'VERSION="{VERSION}"', 'VERSION="9.10.0"'))
    assert _comeni(later, env, "start").returncode == 0
    for _ in range(6):
        assert _comeni(later, env, "backup").returncode == 0
    assert list((_home(env) / "backups").glob("*before-upgrade*.tar.gz"))


def test_restore_brings_back_settings_files_and_databases(installable):
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    (_home(env) / "drafts" / "d1").mkdir()
    (_home(env) / "drafts" / "d1" / "pipeline.yml").write_text("kept")
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    saved = (_home(env) / "settings.env").read_text()
    shutil.rmtree(_home(env) / "drafts" / "d1")
    (_home(env) / "settings.env").write_text(saved.replace("COMENI_SETTINGS_KEY=", "X="))
    done = _typed(copy, env, "RESTORE", "restore", str(made))
    assert done.returncode == 0, done.stderr
    assert (_home(env) / "drafts" / "d1" / "pipeline.yml").read_text() == "kept"
    assert (_home(env) / "settings.env").read_text() == saved
    restored = Path(f"{log}.restored").read_text()
    assert "dump of mendel" in restored and "dump of wiener" in restored
    assert "comeni_comeni-pg" in Path(f"{log}.removed").read_text(), "a fresh database first"


def test_restore_needs_the_word_and_keeps_a_copy_of_what_it_replaces(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    refused = _typed(copy, env, "no", "restore", str(made))
    assert refused.returncode != 0
    assert len(list((_home(env) / "backups").glob("*.tar.gz"))) == 1
    done = _typed(copy, env, "RESTORE", "restore", str(made))
    assert done.returncode == 0, done.stderr
    assert len(list((_home(env) / "backups").glob("*before-restore*.tar.gz"))) == 1


def test_restore_refuses_a_backup_from_a_newer_release(installable, bundle, tmp_path):
    copy, env, _ = installable
    later = tmp_path / "later"
    shutil.copytree(bundle, later)
    (later / "comeni").write_text((later / "comeni").read_text()
                                  .replace(f'VERSION="{VERSION}"', 'VERSION="9.10.0"'))
    assert _comeni(later, env, "start").returncode == 0
    assert _comeni(later, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    done = _typed(copy, env, "RESTORE", "restore", str(made))
    assert done.returncode == 2 and "9.10.0" in done.stderr


def test_a_database_from_another_postgres_major_is_refused(installable):
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = _comeni(copy, env, "start", FAKE_VOLUMES="comeni_comeni-pg", FAKE_PG_VERSION="16")
    assert done.returncode == 2 and "PostgreSQL 16" in done.stderr and "backup" in done.stderr
    assert " up " not in f" {log.read_text().splitlines()[-1]} "


def test_the_registry_is_the_images_own_not_a_stale_volume(bundle):
    compose = yaml.safe_load((bundle / "compose.yml").read_text())
    assert "comeni-registry" not in compose.get("volumes", {})
    for name, service in compose["services"].items():
        for volume in service.get("volumes", []):
            assert volume.get("target") != "/app/registry", name


def test_the_launcher_says_to_mount_a_data_folder(launcher):
    env, _, _ = launcher
    done = _launch(env, "start", "--data", "/srv/sequencing")
    assert done.returncode == 2
    assert "-v /srv/sequencing:/srv/sequencing:ro" in done.stderr


@pytest.mark.parametrize("script", ["ops/release/comeni.in", "ops/release/install.sh.in",
                                    "ops/release/launch.sh", "tools/release_smoke.sh"])
def test_every_release_script_parses_in_old_bash(script):
    """macOS's /bin/sh is bash 3.2, which reads a ' inside "${x:-…}" as a quote even in POSIX
    mode (0.1.1 and 0.1.2 failed to parse there). `bash -n` outside POSIX mode reads it the
    same way, so it stands in for the old bash; Fedora's sh does not."""
    done = subprocess.run(["bash", "-n", str(ROOT / script)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


# ── second review (2026-12-30) ────────────────────────────────────────────────────────────


def _run_results(env):
    results = _home(env) / "wiener" / "work" / "run-1" / "results" / "counts.tsv"
    results.parent.mkdir(parents=True, exist_ok=True)
    results.write_text("gene\tcount")
    return results


def test_restore_keeps_results_the_backup_does_not_hold(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    results = _run_results(env)
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    done = _typed(copy, env, "RESTORE", "restore", str(made))
    assert done.returncode == 0, done.stderr
    assert results.read_text() == "gene\tcount", "results not in the backup are left alone"


def test_restore_keeps_the_local_models_volume(installable):
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    assert _typed(copy, env, "RESTORE", "restore", str(made)).returncode == 0
    assert not any(" down" in f" {c}" and "--volumes" in c
                   for c in log.read_text().splitlines()), "down --volumes takes every volume"
    assert Path(f"{log}.removed").read_text().split() == ["comeni_comeni-pg"]


def test_restore_resets_this_machines_user(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    path = _home(env) / "settings.env"
    path.write_text(path.read_text().replace(f"DOCKER_UID={os.getuid()}", "DOCKER_UID=4242"))
    assert _comeni(copy, env, "start").returncode == 0
    assert _settings(env)["DOCKER_UID"] == str(os.getuid()), "always this machine's user"


def test_restore_keeps_this_installs_project(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    path = _home(env) / "settings.env"
    path.write_text(path.read_text().replace("COMPOSE_PROJECT_NAME=comeni\n",
                                             "COMPOSE_PROJECT_NAME=comeni-mine\n"))
    assert _typed(copy, env, "RESTORE", "restore", str(made)).returncode == 0
    assert _settings(env)["COMPOSE_PROJECT_NAME"] == "comeni-mine"


def test_restore_takes_this_machines_data_folders(installable, tmp_path):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    data, refs = tmp_path / "seq", tmp_path / "refs"
    data.mkdir()
    refs.mkdir()
    done = subprocess.run(["sh", str(copy / "comeni"), "restore", str(made), "--data", str(data),
                           "--references", str(refs)], cwd=copy, env=env, input="RESTORE\n",
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert _settings(env)["COMENI_DATA_ROOT"] == str(data)
    assert _settings(env)["COMENI_REFERENCE_ROOT"] == str(refs)


def test_a_reference_folder_is_given_once_and_kept(installable, tmp_path):
    copy, env, _ = installable
    refs = tmp_path / "genomes"
    refs.mkdir()
    assert _comeni(copy, env, "start", "--references", str(refs)).returncode == 0
    assert _settings(env)["COMENI_REFERENCE_ROOT"] == str(refs)


def test_a_missing_data_folder_is_named(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", FAKE_UP_FAILS=(
        "Error response from daemon: invalid mount config for type \"bind\": "
        "bind source path does not exist: /old/machine/seq"))
    assert done.returncode == 1 and "/old/machine/seq" in done.stderr and "--data" in done.stderr


def test_a_broken_install_is_told_how_to_restore_anyway(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    [made] = list((_home(env) / "backups").glob("*.tar.gz"))
    done = _typed(copy, {**env, "FAKE_DUMP_FAILS": "1"}, "RESTORE", "restore", str(made))
    assert done.returncode != 0 and "--replace" in done.stderr


def test_a_moved_folder_keeps_data_that_lived_inside_it(installable):
    copy, env, _ = installable
    inside = _home(env) / "seq"
    assert _comeni(copy, env, "start").returncode == 0
    inside.mkdir()
    assert _comeni(copy, env, "start", "--data", str(inside)).returncode == 0
    moved = Path(env["HOME"]) / "moved"
    shutil.move(str(_home(env)), str(moved))
    assert _comeni(copy, {**env, "COMENI_HOME": str(moved)}, "start").returncode == 0
    settings = (moved / "settings.env").read_text()
    assert f"COMENI_DATA_ROOT={moved}/seq\n" in settings


def test_the_command_on_the_path_follows_a_moved_folder(installable, release):
    _, env, _ = installable
    base, installer = release
    local_bin = Path(env["HOME"]) / ".local" / "bin"
    local_bin.mkdir(parents=True)
    env = {**env, "PATH": f"{local_bin}:{env['PATH']}"}
    assert _run_installer(installer, env, base).returncode == 0
    text = (local_bin / "comeni").read_text()
    assert str(_home(env)) not in text and "comeni/home" in text, "reads the remembered folder"


def test_uninstall_backs_up_and_warns_the_database_is_unprotected(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = _comeni(copy, env, "uninstall")
    assert done.returncode == 0, done.stderr
    assert list((_home(env) / "backups").glob("*before-uninstall.tar.gz"))
    assert "prune" in done.stdout


def test_a_backup_puts_a_stopped_install_back_to_stopped(installable):
    copy, env, log = installable
    assert _comeni(copy, env, "start").returncode == 0
    assert _comeni(copy, env, "stop").returncode == 0
    assert _comeni(copy, env, "backup").returncode == 0
    assert log.read_text().splitlines()[-1].endswith("stop postgres")


def test_a_given_docker_socket_is_used(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", DOCKER_SOCKET="/run/user/1000/docker.sock")
    assert done.returncode == 0, done.stderr
    assert _settings(env)["DOCKER_SOCKET"] == "/run/user/1000/docker.sock"


def test_the_launcher_refuses_a_backup_folder_it_cannot_see(launcher):
    env, _, _ = launcher
    assert _launch(env).returncode == 0
    done = _launch(env, "backup", "--to", "/media/usb")
    assert done.returncode == 2 and "-v /media/usb:/media/usb" in done.stderr


def test_the_launcher_says_to_mount_a_backup_to_restore(launcher):
    env, _, _ = launcher
    assert _launch(env).returncode == 0
    done = _launch(env, "restore", "/media/usb/comeni-backup.tar.gz")
    assert done.returncode == 2 and "-v /media/usb:/media/usb" in done.stderr


def test_the_launcher_refreshes_a_release_folder_that_differs(launcher):
    env, home, _ = launcher
    assert _launch(env).returncode == 0
    placed = home / "releases" / f"comeni-{VERSION}" / "comeni"
    placed.write_text("# stale\n" + placed.read_text())
    assert _launch(env, "status").returncode == 0
    assert not placed.read_text().startswith("# stale")


def test_the_launchers_command_follows_a_moved_folder(launcher):
    env, home, _ = launcher
    assert _launch(env).returncode == 0
    text = (home / "comeni").read_text()
    assert str(home) not in text and '$(dirname "$0")' in text


# ── local model servers, with no hand edit ──────────────────────────────────────────────


def test_services_that_call_models_can_reach_a_server_on_this_machine(bundle):
    """Ollama or LM Studio on the host is http://host.docker.internal:…, which Linux containers
    only resolve when Compose maps it (Docker Desktop does it on its own)."""
    services = yaml.safe_load((bundle / "compose.yml").read_text())["services"]
    calling = [n for n, s in services.items() if "COMENI_AI_BASE_URL" in json.dumps(s)]
    assert calling
    for name in calling:
        assert "host.docker.internal:host-gateway" in services[name].get("extra_hosts", []), name


def test_local_models_are_turned_on_and_off_at_start(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", "--local-models")
    assert done.returncode == 0, done.stderr
    assert _settings(env)["COMPOSE_PROFILES"] == "ai"
    assert "add-model" in done.stdout
    assert _comeni(copy, env, "start", "--no-local-models").returncode == 0
    assert _settings(env)["COMPOSE_PROFILES"] == ""


def test_a_local_model_is_downloaded_by_a_command(installable):
    copy, env, log = installable
    assert _comeni(copy, env, "start", "--local-models").returncode == 0
    done = _comeni(copy, env, "add-model", "qwen3:8b")
    assert done.returncode == 0, done.stderr
    assert log.read_text().splitlines()[-1].endswith("exec -T ollama ollama pull qwen3:8b")
    assert "pulling layer" not in done.stdout, "the download's progress goes to the log"


def test_adding_a_model_without_local_models_says_how_to_turn_them_on(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    done = _comeni(copy, env, "add-model", "qwen3:8b")
    assert done.returncode == 2 and "--local-models" in done.stderr


def test_how_many_model_jobs_run_at_once_is_an_option(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start", "--model-jobs", "4").returncode == 0
    assert _settings(env)["COMENI_AI_MAX_CONCURRENT_JOBS"] == "4"
    refused = _comeni(copy, env, "start", "--model-jobs", "many")
    assert refused.returncode == 2 and _settings(env)["COMENI_AI_MAX_CONCURRENT_JOBS"] == "4"


# ── the run side through the browser, with no token to copy (0.1.3 manual test) ─────────


def test_the_web_proxy_token_is_the_installs_choice(bundle):
    web = yaml.safe_load((bundle / "compose.yml").read_text())["services"]["web"]
    assert "WIENER_PROXY_AUTHORIZATION=${WIENER_PROXY_AUTHORIZATION:-}" in web["environment"]


def test_a_private_install_lets_the_browser_reach_runs_without_a_token(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start").returncode == 0
    token = _settings(env)["WIENER_API_TOKEN"]
    assert token and _settings(env)["WIENER_PROXY_AUTHORIZATION"] == f"Bearer {token}"


def test_a_shared_install_asks_for_the_token_and_says_how_to_get_it(installable):
    copy, env, _ = installable
    shared = _comeni(copy, env, "start", "--share")
    assert shared.returncode == 0, shared.stderr
    assert _settings(env)["WIENER_PROXY_AUTHORIZATION"] == ""
    assert "comeni token" in shared.stdout
    shown = _comeni(copy, env, "token")
    assert shown.returncode == 0 and _settings(env)["WIENER_API_TOKEN"] in shown.stdout
    assert _comeni(copy, env, "start", "--private").returncode == 0
    assert _settings(env)["WIENER_PROXY_AUTHORIZATION"].startswith("Bearer ")


def test_the_smoke_run_asks_wiener_through_the_proxy_as_a_browser_does():
    text = (ROOT / "tools" / "release_smoke.sh").read_text()
    assert "/api/wiener/settings" in text


def test_maintainer_runs_the_forge_image_with_the_forge_on(installable):
    copy, env, _ = installable
    done = _comeni(copy, env, "start", "--maintainer")
    assert done.returncode == 0, done.stderr
    kept = _settings(env)
    assert kept["COMENI_SERVER_IMAGE"] == release_bundle.FORGE_IMAGE
    assert kept["COMENI_FORGE"] == "on"


def test_the_maintainer_choice_is_remembered(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start", "--maintainer").returncode == 0
    assert _comeni(copy, env, "start").returncode == 0
    assert _settings(env)["COMENI_FORGE"] == "on"


def test_no_maintainer_switches_back(installable):
    copy, env, _ = installable
    assert _comeni(copy, env, "start", "--maintainer").returncode == 0
    done = _comeni(copy, env, "start", "--no-maintainer")
    assert done.returncode == 0, done.stderr
    kept = _settings(env)
    assert kept["COMENI_SERVER_IMAGE"] == release_bundle.PYTHON_IMAGE
    assert kept["COMENI_FORGE"] == "off"
