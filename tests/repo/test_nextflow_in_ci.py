"""The Nextflow behaviour tests run where `make check` runs (audit 5, item 3).

They skip without Nextflow and are not `slow`, and CI ran `make check` before installing it, so
five of them, the sample-name injection guard among them, ran in no lane at all."""

import yaml
from support.paths import ROOT
from support.pytest_bootstrap import nextflow_skip_fails

LANES = {".github/workflows/ci.yml": "check", ".github/workflows/release.yml": None}


def _jobs(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text())["jobs"]


def _lanes():
    for path, only in LANES.items():
        for name, job in _jobs(path).items():
            runs = [str(step.get("run", "")) for step in job.get("steps", [])]
            if (only is None or name == only) and any("make check" in run for run in runs):
                yield path, name, job


def test_nextflow_is_installed_before_make_check_in_every_lane():
    lanes = list(_lanes())
    assert len(lanes) >= 2
    for path, name, job in lanes:
        steps = job["steps"]
        check = next(i for i, step in enumerate(steps) if "make check" in str(step.get("run", "")))
        installs = [i for i, step in enumerate(steps)
                    if "setup-nextflow" in str(step.get("uses", ""))]
        assert installs and installs[0] < check, f"{path}:{name} runs make check without Nextflow"


def test_every_lane_turns_a_nextflow_skip_into_a_failure():
    for path, name, job in _lanes():
        steps = job["steps"]
        check = next(step for step in steps if "make check" in str(step.get("run", "")))
        env = {**job.get("env", {}), **check.get("env", {})}
        assert env.get("COMENI_REQUIRE_NEXTFLOW") == "1", f"{path}:{name}"


def test_require_nextflow_turns_only_a_nextflow_skip_into_a_failure():
    required = {"COMENI_REQUIRE_NEXTFLOW": "1"}
    assert nextflow_skip_fails("needs Nextflow", required)
    assert nextflow_skip_fails("nextflow not installed", required)
    assert not nextflow_skip_fails("no database", required)
    assert not nextflow_skip_fails("needs Nextflow", {})


def test_the_hook_turns_a_real_skip_into_a_failure(tmp_path):
    """The wiring, not only the rule: a test that skips for want of Nextflow fails under the
    switch and skips without it (review of audit 5, M6)."""
    import os
    import subprocess
    import sys

    (tmp_path / "test_needs.py").write_text(
        "import pytest\n\ndef test_x():\n    pytest.skip('needs Nextflow')\n")

    def outcome(**env):
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "support.pytest_bootstrap",
             "-p", "no:cacheprovider", "-o", "addopts=", str(tmp_path / "test_needs.py")],
            cwd=tmp_path, capture_output=True, text=True, timeout=120,
            env={**os.environ, "PYTHONPATH": str(ROOT / "tests"), **env})
        return done.returncode, done.stdout

    assert outcome(COMENI_REQUIRE_NEXTFLOW="1")[0] == 1
    assert outcome(COMENI_REQUIRE_NEXTFLOW="")[0] == 0
