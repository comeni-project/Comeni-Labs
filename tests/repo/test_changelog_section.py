"""One version's notes, extracted from the changelog. `tools/changelog_section.py`.

Comeni releases as one product version (decided 2026-12-03): one tag, one changelog section,
one GitHub Release. The section keeps a `###` heading per package, so a reader still sees what
changed where, and the release notes are the whole section.
"""

import pathlib
import subprocess
import sys

import pytest
from support.paths import ROOT

_KIND_OF_DIR = {
    "contracts": "contract",
    "vocabularies": "vocabulary",
    "measurements": "measurement",
    "roles": "role",
    "rules": "rule",
}


def _declared(path, body: str) -> str:
    """Prepend what a fixture's file declares, derived from the directory it is written into.

    Since comeni-registry#1 a declared file says what it is and the loader no longer reads the
    directory. These fixtures still *write* into kind-named directories, which is now only a
    habit — and the habit is what tells this helper which line to add, so the fixtures keep
    their shape and their subject stays readable.

    Idempotent, because several fixtures write a file twice to check that something changed.
    """
    path = pathlib.Path(path)
    # Walk *ancestors*, not just the immediate parent: real layers nest, and
    # `tools/nf-core/fastqc/fastqc.contract.yml` sits two levels down from the directory that
    # names it.
    kind = next(
        (_KIND_OF_DIR[p.name] for p in path.parents if p.name in _KIND_OF_DIR), None
    )
    if kind is None or body.lstrip().startswith("declares:"):
        return body
    header = f"declares: {kind}\n"
    if kind in ("vocabulary", "measurement"):
        header += f"id: {path.name.removesuffix('.yml').removesuffix('.yaml')}\n"
    return header + body

TOOL = ROOT / "tools" / "changelog_section.py"

SAMPLE = """\
# Changelog

## [Unreleased]

### comeni-core

- something not yet released

## [0.2.0] - 2026-09-01

### comeni-core

- a thing
- another thing

### mendel-compiler

- a compiler thing

## [0.1.0] - 2026-08-01

### comeni-core

- the first thing
"""


def _run(changelog: pathlib.Path, version: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), version, "--changelog", str(changelog)],
        capture_output=True, text=True, check=False,
    )


def test_the_tool_exists():
    """Every refusal test below asserts a non-zero exit, which a **missing** script also
    produces. Three of them passed before the script was written."""
    assert TOOL.is_file(), f"{TOOL} does not exist; the refusal tests below prove nothing"


@pytest.fixture
def changelog(tmp_path):
    path = tmp_path / "CHANGELOG.md"
    path.write_text(_declared(path, SAMPLE))
    return path


def test_it_extracts_the_whole_version_with_its_packages(changelog):
    result = _run(changelog, "0.2.0")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == (
        "### comeni-core\n\n- a thing\n- another thing\n\n"
        "### mendel-compiler\n\n- a compiler thing")


def test_it_stops_at_the_next_version(changelog):
    assert "the first thing" not in _run(changelog, "0.2.0").stdout


def test_it_reads_the_right_version(changelog):
    result = _run(changelog, "0.1.0")
    assert result.stdout.strip() == "### comeni-core\n\n- the first thing"


def test_a_missing_version_is_refused(changelog):
    result = _run(changelog, "9.9.9")
    assert result.returncode != 0
    assert "9.9.9" in result.stderr


def test_an_empty_version_is_refused(tmp_path):
    """A release with empty notes is worse than a refused release: it looks finished."""
    path = tmp_path / "CHANGELOG.md"
    path.write_text("# Changelog\n\n## [0.3.0] - 2026-10-01\n\n## [0.2.0] - 2026-09-01\n\n- x\n")
    result = _run(path, "0.3.0")
    assert result.returncode != 0
    assert "0.3.0" in result.stderr


def test_unreleased_is_not_a_version(changelog):
    """`## [Unreleased]` must never satisfy a version lookup, or a release would ship the
    notes for everything that has *not* been released."""
    result = _run(changelog, "Unreleased")
    assert result.returncode != 0
    assert "something not yet released" not in result.stdout
