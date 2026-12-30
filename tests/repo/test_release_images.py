"""The images a release publishes work for any lab, and carry only what they use.

Slow: each test module builds images with Docker. The release image is the `runtime` target (no
git: the forge needs a source install); the development Compose builds `forge`, which adds git.
"""

import json
import shutil
import subprocess

import pytest
from support.paths import ROOT

pytestmark = pytest.mark.slow

RUNTIME_IMAGE = "comeni-release-test:runtime"
FORGE_IMAGE = "comeni-release-test:forge"
WEB_IMAGE = "comeni-release-test:web"
LAUNCHER_IMAGE = "comeni-release-test:launcher"
SOCKET = "/var/run/docker.sock"

PIPELINE = """
process greet {
    output: stdout
    script: "echo hello from nextflow"
}
workflow { greet() | view }
"""


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], cwd=ROOT, capture_output=True, text=True,
                          check=check, timeout=3600)


def _run(image: str, script: str, user: str = "4321:4321") -> subprocess.CompletedProcess:
    return _docker("run", "--rm", "--user", user, "--entrypoint", "sh", image, "-c", script,
                   check=False)


@pytest.fixture(scope="module")
def built():
    if shutil.which("docker") is None:
        pytest.fail("Docker is needed to build the release images")
    labels = ["--build-arg", "VERSION=9.9.9", "--build-arg", "REVISION=abc1234"]
    _docker("buildx", "build", "--load", "--target", "runtime", "-t", RUNTIME_IMAGE, *labels, ".")
    _docker("buildx", "build", "--load", "--target", "forge", "-t", FORGE_IMAGE, *labels, ".")
    _docker("buildx", "build", "--load", "-t", WEB_IMAGE, "-f", "frontend/Dockerfile", *labels,
            ".")
    yield
    _docker("image", "rm", "-f", RUNTIME_IMAGE, FORGE_IMAGE, WEB_IMAGE, check=False)


def test_nextflow_runs_a_pipeline_under_a_user_the_image_was_not_built_for(built):
    """A lab's uid is not 1000, and the trimmed Java must still carry what Nextflow uses: a real
    run (Groovy, the local executor, the task's script) on that Java, as that user."""
    ran = _run(RUNTIME_IMAGE, f"cd /tmp && cat > main.nf <<'NF'\n{PIPELINE}\nNF\n"
                              "nextflow -q run main.nf")
    assert ran.returncode == 0, (ran.stdout + ran.stderr)[-3000:]
    assert "hello from nextflow" in ran.stdout


def test_the_services_start_their_apps(built):
    ran = _run(RUNTIME_IMAGE, "python -c 'from mendel_agent.main import create_app as m; m(); "
                              "from wiener_api.main import create_app as w; w(); print(\"ok\")'")
    assert ran.returncode == 0 and "ok" in ran.stdout, ran.stderr[-3000:]


def test_the_release_image_has_the_docker_client_and_no_git(built):
    ran = _run(RUNTIME_IMAGE, "docker --version && ! command -v git && ! command -v dockerd")
    assert ran.returncode == 0, ran.stdout + ran.stderr


def test_the_forge_image_adds_git(built):
    ran = _run(FORGE_IMAGE, "git --version")
    assert ran.returncode == 0, ran.stderr


def test_the_docs_tooling_is_not_in_the_image(built):
    ran = _run(RUNTIME_IMAGE,
               "python -c 'import mkdocs' 2>/dev/null && echo present || echo absent")
    assert ran.stdout.strip() == "absent"


@pytest.fixture(scope="module")
def launcher(tmp_path_factory):
    """The Docker-only launcher, built from a bundle generated for version 9.9.9."""
    import sys

    out = tmp_path_factory.mktemp("bundle")
    subprocess.run([sys.executable, "tools/release_bundle.py", "--version", "9.9.9",
                    "--out", str(out)], cwd=ROOT, check=True, capture_output=True)
    _docker("buildx", "build", "--load", "-t", LAUNCHER_IMAGE, "-f",
            "ops/release/launcher.Dockerfile", "--build-arg", "VERSION=9.9.9",
            "--build-arg", "REVISION=abc1234", "--build-context",
            f"bundle={out / 'comeni-9.9.9'}", ".")
    yield
    _docker("image", "rm", "-f", LAUNCHER_IMAGE, check=False)


def _launch(home, *args):
    return _docker("run", "--rm", "-v", f"{SOCKET}:{SOCKET}", "-v", f"{home}:{home}",
                   "-e", f"COMENI_HOME={home}", LAUNCHER_IMAGE, *args, check=False)


def test_the_launcher_works_as_the_folders_owner_not_root(launcher, tmp_path):
    import os

    home = tmp_path / "comeni"
    home.mkdir()
    ran = _launch(home, "doctor")
    assert ran.returncode == 0, (ran.stdout + ran.stderr)[-3000:]
    assert "Comeni Labs 9.9.9" in ran.stdout
    # The bundle's script on the launcher's BusyBox tools: its machine checks pass there too.
    assert "This machine is ready" in ran.stdout, ran.stdout + ran.stderr
    placed = home / "releases" / "comeni-9.9.9" / "compose.yml"
    assert placed.is_file()
    for path in (placed, home / "comeni"):
        assert path.stat().st_uid == os.getuid(), f"{path} is not the folder owner's"


def test_the_launcher_carries_the_docker_client_and_compose_only(launcher):
    ran = _docker("run", "--rm", "--entrypoint", "sh", LAUNCHER_IMAGE, "-c",
                  "docker --version && docker compose version && ! docker buildx version",
                  check=False)
    assert ran.returncode == 0, ran.stdout + ran.stderr


def test_the_launcher_restores_read_only_folders(launcher, tmp_path):
    """A backup holds read-only registry layers; BusyBox's tar cannot unpack those as a normal
    user, so the launcher carries GNU tar."""
    import os

    layer = tmp_path / "src" / "registries" / "v1" / "layer"
    layer.mkdir(parents=True)
    (layer / "a.yml").write_text("x")
    for path in (layer / "a.yml", layer, layer.parent):
        path.chmod(0o555)
    try:
        subprocess.run(["tar", "-czf", str(tmp_path / "a.tar.gz"), "registries"],
                       cwd=tmp_path / "src", check=True)
        (tmp_path / "out").mkdir()
        ran = _docker("run", "--rm", "-u", f"{os.getuid()}:{os.getgid()}", "-v",
                      f"{tmp_path}:{tmp_path}", "--entrypoint", "sh", LAUNCHER_IMAGE, "-c",
                      f"cd {tmp_path}/out && tar -xzf {tmp_path}/a.tar.gz", check=False)
        assert ran.returncode == 0, ran.stderr
        assert (tmp_path / "out" / "registries" / "v1" / "layer" / "a.yml").read_text() == "x"
    finally:
        subprocess.run(["chmod", "-R", "u+w", str(tmp_path)], check=False)


def test_the_launcher_refuses_a_folder_docker_made_for_root(launcher, tmp_path):
    home = tmp_path / "missing" / "comeni"   # Docker creates a missing mount source as root
    try:
        ran = _launch(home)
        assert ran.returncode == 2
        assert "belongs to root" in ran.stderr and "mkdir -p ~/comeni" in ran.stderr
    finally:
        _docker("run", "--rm", "-v", f"{tmp_path}:{tmp_path}", "--entrypoint", "rm",
                LAUNCHER_IMAGE, "-rf", str(tmp_path / "missing"), check=False)


@pytest.mark.parametrize("image", [RUNTIME_IMAGE, WEB_IMAGE, LAUNCHER_IMAGE])
def test_each_image_says_where_it_came_from(built, launcher, image):
    labels = json.loads(_docker("inspect", image).stdout)[0]["Config"]["Labels"] or {}
    assert labels.get("org.opencontainers.image.source") == \
        "https://github.com/comeni-project/Comeni-Labs"
    assert labels.get("org.opencontainers.image.version") == "9.9.9"
    assert labels.get("org.opencontainers.image.revision") == "abc1234"
    assert labels.get("org.opencontainers.image.licenses") == "Apache-2.0"
