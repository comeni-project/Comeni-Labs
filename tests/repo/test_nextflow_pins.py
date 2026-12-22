"""One Nextflow runs everywhere Comeni runs it (audit 4, X20): the Dockerfile, the download's
image and CI each named a version, and CI named none, so its gates ran whatever was newest."""

import re

import yaml
from comeni_core.spell.directives import NEXTFLOW_RUN
from mendel_compiler import docker_run
from support.paths import ROOT


def _setup_steps():
    for name in ("ci.yml", "nightly.yml"):
        workflow = yaml.safe_load((ROOT / ".github/workflows" / name).read_text())
        for job in workflow["jobs"].values():
            for step in job.get("steps", []):
                if "nf-core/setup-nextflow" in str(step.get("uses", "")):
                    yield name, step


def test_every_place_runs_the_one_nextflow():
    dockerfile = re.search(r"NXF_VER=(\S+)", (ROOT / "Dockerfile").read_text())
    assert dockerfile and dockerfile.group(1) == NEXTFLOW_RUN
    assert f":{NEXTFLOW_RUN}@" in docker_run.IMAGE
    steps = list(_setup_steps())
    assert steps
    assert {name: str(step.get("with", {}).get("version")) for name, step in steps} \
        == {name: NEXTFLOW_RUN for name, _ in steps}
