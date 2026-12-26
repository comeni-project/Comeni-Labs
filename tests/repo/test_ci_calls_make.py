"""The pull-request check runs `make check` itself (audit 4, X20): it copied the steps by hand
and drifted, so a pull request could merge what the release's `make check` then refused."""

import yaml
from support.paths import ROOT

CI = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
COPIED = ("uv run pytest", "ruff check", "tools/generate_", "tools/check_", "tools/docs_status")


def _runs(job: str) -> list[str]:
    return [str(step.get("run", "")) for step in CI["jobs"][job]["steps"]]


def test_the_check_job_runs_make_check_and_copies_none_of_it():
    runs = _runs("check")
    assert any("make check" in run for run in runs)
    assert [run for run in runs if any(copied in run for copied in COPIED)] == []
    assert any("--group docs" in run for run in runs)
    assert {"COMENI_REQUIRE_DB", "COMENI_REQUIRE_AZURITE"} <= set(CI["jobs"]["check"]["env"])


def test_every_package_is_built():
    assert any("uv build --all-packages" in run for run in _runs("build"))
