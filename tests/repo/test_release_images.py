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


@pytest.mark.parametrize("image", [RUNTIME_IMAGE, WEB_IMAGE])
def test_each_image_says_where_it_came_from(built, image):
    labels = json.loads(_docker("inspect", image).stdout)[0]["Config"]["Labels"] or {}
    assert labels.get("org.opencontainers.image.source") == \
        "https://github.com/comeni-project/Comeni-Labs"
    assert labels.get("org.opencontainers.image.version") == "9.9.9"
    assert labels.get("org.opencontainers.image.revision") == "abc1234"
    assert labels.get("org.opencontainers.image.licenses") == "Apache-2.0"
