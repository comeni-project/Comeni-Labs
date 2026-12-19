"""`run.sh` for real: the small STAR pipeline runs its public test through Docker, by somebody whose
`PATH` has neither Nextflow nor Java."""

import os
import shutil
import subprocess

import pytest
from mendel_api.services import bundle
from mendel_compiler import docker_run, pipeline_file, staging
from mendel_resolver import layers
from mendel_resolver.measure_steps import steps_for
from support.paths import ROOT
from support.star_pipeline import star_pipeline

SOCKET = "/var/run/docker.sock"


@pytest.mark.slow
@pytest.mark.skipif(shutil.which("docker") is None, reason="needs Docker")
def test_a_downloaded_pipeline_runs_with_only_docker(tmp_path):
    stack = layers.load(ROOT / "registry")
    pipeline = star_pipeline(stack, with_index=True)
    out = tmp_path / "pipeline"
    out.mkdir()
    for name, text in bundle.runnable(pipeline_file.dump(pipeline), pipeline, []):
        (out / name).write_text(text)
    staging.stage(pipeline, stack.modules, out,
                  measuring=steps_for(stack.inspection, stack.registry))
    (out / "run.sh").write_text(docker_run.render(pipeline, needs=["input"], bundled=False))
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("bash", "cat", "dirname", "docker", "id", "mkdir"):
        (tools / name).symlink_to(shutil.which(name))
    before = os.stat(SOCKET)

    ran = subprocess.run([str(tools / "bash"), str(out / "run.sh"), "test"], text=True,
                         capture_output=True, env={"PATH": str(tools), "HOME": str(tmp_path)})

    assert ran.returncode == 0, ran.stdout[-4000:] + ran.stderr[-2000:]
    results = [p for p in (out / "results").rglob("*") if p.is_file()]
    assert any(p.suffix == ".bam" for p in results), results
    assert {p.stat().st_uid for p in out.rglob("*") if p.exists()} == {os.getuid()}
    after = os.stat(SOCKET)
    assert (before.st_uid, before.st_gid, before.st_mode) == (after.st_uid, after.st_gid,
                                                              after.st_mode)
