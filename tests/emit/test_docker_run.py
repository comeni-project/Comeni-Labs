"""`run.sh`: a downloaded pipeline run by somebody who has Docker and nothing else.

The script is run for real against a `docker` that records what it was asked, so these say what
a person's command becomes. `test_docker_run_built.py` runs the real one.
"""

import os
import re
import subprocess
from pathlib import Path

import pytest
from mendel_compiler import docker_run, readme
from mendel_compiler.emit import test_samplesheet as samplesheet_of
from mendel_compiler.inputs import form_of
from mendel_resolver import layers
from support.paths import ROOT
from support.star_pipeline import star_pipeline

BASH = "/bin/bash"


@pytest.fixture(scope="module")
def stack():
    return layers.load(ROOT / "registry")


@pytest.fixture(scope="module")
def runnable(stack):
    return star_pipeline(stack, with_index=True)


@pytest.fixture(scope="module")
def untestable(stack):
    return star_pipeline(stack, with_index=False)


class Bench:
    """A pipeline folder holding `run.sh`, and a `docker` that writes down its arguments."""

    def __init__(self, root: Path, folder: str = "pipeline-1a2b") -> None:
        self.folder = root / folder
        self.folder.mkdir()
        self.bin = root / "bin"
        self.bin.mkdir()
        self.said = root / "asked.txt"
        self.docker()

    def docker(self, info: str = "echo '20 33258262528 [name=seccomp]'") -> None:
        fake = self.bin / "docker"
        fake.write_text(f'#!{BASH}\nif [ "$1" = info ]; then {info}; exit; fi\n'
                        f'printf "%s\\n" "$@" > "{self.said}"\n')
        fake.chmod(0o755)

    def run(self, script: str, *args: str, path: str | None = None, cwd: Path | None = None,
            **env: str) -> subprocess.CompletedProcess:
        (self.folder / "run.sh").write_text(script)
        clean = {k: v for k, v in os.environ.items() if k != "DOCKER_HOST"}
        return subprocess.run([BASH, str(self.folder / "run.sh"), *args], text=True,
                              capture_output=True, cwd=cwd or self.folder.parent, timeout=20,
                              env={**clean, "PATH": path or f"{self.bin}:/usr/bin:/bin", **env})

    @property
    def asked(self) -> list[str]:
        return self.said.read_text().splitlines()

    @property
    def nextflow(self) -> list[str]:
        """What Nextflow itself is given: everything from its own `run .` on."""
        asked = self.asked
        at = next(i for i in range(len(asked)) if asked[i:i + 2] == ["run", "."])
        return asked[at:]


@pytest.fixture
def bench(tmp_path):
    return Bench(tmp_path)


def _pair(arguments: list[str], flag: str) -> list[str]:
    return [arguments[i + 1] for i, a in enumerate(arguments) if a == flag]


def test_the_image_is_the_nextflow_comeni_runs():
    version = re.search(r"^ENV NXF_VER=(\S+)$", (ROOT / "Dockerfile").read_text(), re.M)[1]
    assert re.fullmatch(rf"nextflow/nextflow:{re.escape(version)}@sha256:[0-9a-f]{{64}}",
                        docker_run.IMAGE)


def test_bash_accepts_it(runnable, tmp_path):
    script = tmp_path / "run.sh"
    script.write_text(docker_run.render(runnable, needs=["input"], bundled=False))
    assert subprocess.run([BASH, "-n", str(script)], capture_output=True).returncode == 0


def test_test_runs_the_public_example(runnable, bench):
    ran = bench.run(docker_run.render(runnable, needs=["input"], bundled=False), "test")
    assert ran.returncode == 0, ran.stderr
    assert _pair(bench.nextflow, "-profile") == ["test,docker"]


def test_a_test_ignores_the_bundled_data(runnable, bench):
    """`params.json` would win over the `test` profile and run the person's data instead."""
    bench.run(docker_run.render(runnable, needs=[], bundled=True), "test")
    assert "-params-file" not in bench.nextflow


def test_without_an_example_test_says_so(untestable, bench):
    ran = bench.run(docker_run.render(untestable, needs=["input"], bundled=False), "test")
    assert ran.returncode == 1
    assert "no public test" in ran.stderr
    assert not bench.said.exists()


def test_bundled_data_needs_no_arguments(runnable, bench):
    ran = bench.run(docker_run.render(runnable, needs=[], bundled=True))
    assert ran.returncode == 0, ran.stderr
    assert _pair(bench.nextflow, "-params-file") == ["params.json"]
    assert _pair(bench.nextflow, "-profile") == ["docker"]
    assert _pair(bench.nextflow, "--outdir") == ["results"]


def test_missing_inputs_are_named(runnable, bench):
    script = docker_run.render(runnable, needs=["fasta", "gtf"], bundled=False)
    ran = bench.run(script)
    assert ran.returncode == 1
    assert "--fasta" in ran.stderr and "--gtf" in ran.stderr
    ran = bench.run(script, "--fasta", "x.fa")
    assert ran.returncode == 1
    assert "--fasta" not in ran.stderr and "--gtf" in ran.stderr
    assert bench.run(script, "--fasta", "x.fa", "--gtf=y.gtf").returncode == 0


def test_arguments_pass_through_unsplit(runnable, bench):
    bench.run(docker_run.render(runnable, needs=[], bundled=False), "--title", "a b", "-resume")
    assert "a b" in bench.nextflow
    assert "-resume" in bench.nextflow


def test_a_persons_outdir_replaces_the_default(runnable, bench):
    bench.run(docker_run.render(runnable, needs=[], bundled=False), "--outdir", "mine")
    assert _pair(bench.nextflow, "--outdir") == ["mine"]


def test_data_folder_is_mounted_read_only(runnable, bench, tmp_path):
    data = tmp_path / "my data"
    data.mkdir()
    script = docker_run.render(runnable, needs=[], bundled=False)
    ran = bench.run(script, "--data", "my data", cwd=tmp_path)
    assert ran.returncode == 0, ran.stderr
    assert f"{data}:{data}:ro" in _pair(bench.asked, "-v")
    assert "--data" not in bench.nextflow
    gone = bench.run(script, "--data", "/nowhere")
    assert gone.returncode == 1 and "/nowhere" in gone.stderr


def test_a_file_the_container_cannot_see_is_named(runnable, bench, tmp_path):
    genome = tmp_path / "genome.fa"
    genome.write_text(">1\nA\n")
    script = docker_run.render(runnable, needs=[], bundled=False)
    ran = bench.run(script, "--fasta", str(genome))
    assert ran.returncode == 1
    assert f"--data {tmp_path}" in ran.stderr
    assert bench.run(script, "--data", str(tmp_path), "--fasta", str(genome)).returncode == 0


def test_it_runs_in_its_own_folder(runnable, bench):
    bench.run(docker_run.render(runnable, needs=[], bundled=True))
    assert f"{bench.folder}:{bench.folder}" in _pair(bench.asked, "-v")
    assert _pair(bench.asked, "-w") == [str(bench.folder)]


@pytest.mark.parametrize("folder", ["my pipeline", "pipeline(1)", "lab's", "a:b", "a$b"])
def test_a_folder_nextflow_cannot_work_in_is_refused(runnable, tmp_path, folder):
    """Nextflow writes the path unquoted for a module's own program, so a measuring step fails
    halfway through (walk 2026-12-19). Said before anything starts."""
    bench = Bench(tmp_path, folder)
    ran = bench.run(docker_run.render(runnable, needs=[], bundled=True))
    assert ran.returncode == 1 and str(bench.folder) in ran.stderr and "Move" in ran.stderr
    assert not bench.said.exists()


def _limits(bench) -> str:
    [config] = _pair(bench.nextflow, "-c")
    return (bench.folder / config).read_text()


def test_a_step_never_asks_for_more_than_docker_has(runnable, bench):
    """Steps ask for what a cluster would give, up to 72 GB, and Nextflow stops rather than give
    less (walk 2026-12-19). Docker's own figures: on a Mac it has only part of the machine."""
    bench.run(docker_run.render(runnable, needs=[], bundled=True))
    assert "process.resourceLimits = [ cpus: 20, memory: 30.GB ]" in _limits(bench)


def test_the_test_keeps_its_own_smaller_limits(runnable, bench):
    script = docker_run.render(runnable, needs=[], bundled=False)
    bench.run(script, "test")
    assert "[ cpus: 4, memory: 12.GB, time: 1.h ]" in _limits(bench)
    bench.docker(info="echo '2 8000000000 []'")
    bench.run(script, "test")
    assert "[ cpus: 2, memory: 7.GB, time: 1.h ]" in _limits(bench)


def test_a_persons_own_config_comes_after(runnable, bench):
    bench.run(docker_run.render(runnable, needs=[], bundled=True), "-c", "mine.config")
    assert _pair(bench.nextflow, "-c")[-1] == "mine.config"


def test_docker_that_does_not_say_its_size_still_runs(runnable, bench):
    bench.docker(info="echo ' [name=seccomp]'")
    assert bench.run(docker_run.render(runnable, needs=[], bundled=True)).returncode == 0
    assert _pair(bench.nextflow, "-c") == []


def test_a_folder_named_in_another_alphabet_is_fine(runnable, tmp_path):
    bench = Bench(tmp_path, "análise_ß-1.2")
    ran = bench.run(docker_run.render(runnable, needs=[], bundled=True))
    assert ran.returncode == 0, ran.stderr


def test_no_docker_says_so(runnable, bench, tmp_path):
    script = docker_run.render(runnable, needs=[], bundled=True)
    tools = tmp_path / "tools"
    tools.mkdir()
    for name in ("dirname", "id"):
        (tools / name).symlink_to(f"/usr/bin/{name}")
    absent = bench.run(script, path=str(tools))
    assert absent.returncode == 1 and "Install Docker" in absent.stderr
    bench.docker(info="echo nope >&2; exit 1")
    stopped = bench.run(script)
    assert stopped.returncode == 1 and "not answering" in stopped.stderr
    assert not bench.said.exists()


def test_a_remote_docker_is_refused(runnable, bench):
    script = docker_run.render(runnable, needs=[], bundled=True)
    remote = bench.run(script, DOCKER_HOST="tcp://elsewhere:2375")
    assert remote.returncode == 1 and "another machine" in remote.stderr
    bench.docker(info="echo '20 33258262528 [name=seccomp name=rootless]'")
    rootless = bench.run(script)
    assert rootless.returncode == 1 and "rootless" in rootless.stderr
    assert not bench.said.exists()


def test_a_local_socket_elsewhere_is_used(runnable, bench):
    bench.run(docker_run.render(runnable, needs=[], bundled=True), DOCKER_HOST="unix:///run/d.sock")
    assert "/run/d.sock:/var/run/docker.sock" in _pair(bench.asked, "-v")


def test_the_socket_owner_is_left_alone(runnable):
    """The image's own `NXF_USRMAP` gives the machine's Docker socket to the caller."""
    assert "NXF_USRMAP" not in docker_run.render(runnable, needs=[], bundled=True)


# ---------------- what the README says beside it ----------------


def test_the_bundle_readme_is_unchanged(runnable):
    """A run's zip carries it, and Wiener names a pipeline by its zip's content."""
    assert readme.render(runnable) == (ROOT / "tests/golden/bundle/README.star.md").read_text()


def test_the_readme_describes_only_what_is_there(runnable):
    without = readme.render(runnable, files=["main.nf"], sections=["## A section\n\nwords"])
    assert readme.REPORT not in without
    assert "samplesheet-template.csv" not in without
    assert without.count("## A section") == 1
    assert without.index("## A section") < without.index("## Run its test")
    assert "samplesheet-template.csv" in readme.render(
        runnable, files=["samplesheet-template.csv"])


def test_the_docker_section(runnable):
    said = docker_run.readme(runnable, needs=["gtf"], bundled=False)
    assert "bash run.sh" in said and "bash run.sh test" in said and "--gtf" in said
    assert "Nextflow and Java are not needed" in said
    assert "administrator" in said
    assert "spaces" in said
    bundled = docker_run.readme(runnable, needs=[], bundled=True)
    assert "\nbash run.sh\n" in bundled


def test_the_docker_section_offers_only_a_test_that_exists(untestable):
    assert "run.sh test" not in docker_run.readme(untestable, needs=["input"], bundled=False)


def test_template_is_the_sheet_the_pipeline_reads(runnable, untestable):
    template = form_of(runnable).template_files(runnable)
    assert list(template) == ["samplesheet-template.csv"]
    header = template["samplesheet-template.csv"]
    assert header == samplesheet_of(runnable).splitlines()[0] + "\n"
    # With no example data to borrow, every column is still named.
    columns = form_of(untestable).template_files(untestable)["samplesheet-template.csv"]
    wanted = [c for ch in untestable.channels if ch.grain.value == "sample" for c in ch.columns]
    assert wanted and set(wanted) <= set(columns.strip().split(","))
