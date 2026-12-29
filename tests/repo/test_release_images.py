"""The images a release publishes work for any lab: built once, run under whatever user a host has.

Slow: each test builds an image with Docker.
"""

import json
import shutil
import subprocess

import pytest
from support.paths import ROOT

pytestmark = pytest.mark.slow

PYTHON_IMAGE = "comeni-release-test:python"
WEB_IMAGE = "comeni-release-test:web"


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], cwd=ROOT, capture_output=True, text=True,
                          check=check, timeout=3600)


@pytest.fixture(scope="module")
def built():
    if shutil.which("docker") is None:
        pytest.fail("Docker is needed to build the release images")
    labels = ["--build-arg", "VERSION=9.9.9", "--build-arg", "REVISION=abc1234"]
    _docker("buildx", "build", "--load", "-t", PYTHON_IMAGE, *labels, ".")
    _docker("buildx", "build", "--load", "-t", WEB_IMAGE, "-f", "frontend/Dockerfile", *labels,
            ".")
    yield
    _docker("image", "rm", "-f", PYTHON_IMAGE, WEB_IMAGE, check=False)


def test_nextflow_runs_under_a_user_the_image_was_not_built_for(built):
    """A lab's uid is not 1000: the prebuilt image must still run Nextflow, whose launcher
    writes into its home."""
    ran = _docker("run", "--rm", "--user", "4321:4321", PYTHON_IMAGE, "nextflow", "-version",
                  check=False)
    assert ran.returncode == 0, ran.stderr[-2000:]


@pytest.mark.parametrize("image", [PYTHON_IMAGE, WEB_IMAGE])
def test_each_image_says_where_it_came_from(built, image):
    labels = json.loads(_docker("inspect", image).stdout)[0]["Config"]["Labels"] or {}
    assert labels.get("org.opencontainers.image.source") == \
        "https://github.com/comeni-project/Comeni-Labs"
    assert labels.get("org.opencontainers.image.version") == "9.9.9"
    assert labels.get("org.opencontainers.image.revision") == "abc1234"
    assert labels.get("org.opencontainers.image.licenses") == "Apache-2.0"
