"""A module's history (forge plan, slice 1): its files at a commit, and what changed between two,
read from the forge's clone. Against a local repository: no network in tests."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from mendel_forge.history import NoHistory
from mendel_forge.nfcore.history import NfCoreHistory
from mendel_forge.source import SourceUnavailable

FIXTURES = Path(__file__).parent / "fixtures" / "nf-core"


def _git(repo: Path, *args: str, when: str | None = None) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    if when:
        env |= {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}
    return subprocess.run(["git", "-C", str(repo), *args], check=True, env=env,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path) -> tuple[Path, str, str]:
    """`fastqc` and `star/align` added, then `star/align/main.nf` changed: the two commits."""
    repo = tmp_path / "upstream"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "master")
    for module in ("fastqc", "star/align"):
        shutil.copytree(FIXTURES / module, repo / "modules" / "nf-core" / module)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "add two modules", when="2026-01-01T00:00:00+00:00")
    first = _git(repo, "rev-parse", "HEAD")
    main = repo / "modules" / "nf-core" / "star" / "align" / "main.nf"
    main.write_text(main.read_text() + "\n// a fix\n")
    _git(repo, "commit", "-qam", "star/align: a fix", when="2026-02-01T00:00:00+00:00")
    return repo, first, _git(repo, "rev-parse", "HEAD")


def test_files_at_reads_a_module_as_it_was(repo):
    path, first, second = repo
    history = NfCoreHistory(path)
    before, after = history.files_at("star/align", first), history.files_at("star/align", second)
    assert "main.nf" in before and "meta.yml" in before
    assert "// a fix" not in before["main.nf"] and "// a fix" in after["main.nf"]


def test_diff_names_the_files_and_commits_between(repo):
    path, first, second = repo
    diff = NfCoreHistory(path).diff("star/align", first, second)
    assert [f.path for f in diff.files] == ["main.nf"]
    assert "+// a fix" in diff.files[0].unified
    assert [(c.sha, c.subject) for c in diff.commits] == [(second, "star/align: a fix")]
    assert diff.commits[0].at.year == 2026 and diff.commits[0].at.month == 2


def test_a_module_untouched_between_commits_has_an_empty_diff(repo):
    path, first, second = repo
    diff = NfCoreHistory(path).diff("fastqc", first, second)
    assert diff.files == () and diff.commits == ()


def test_an_unknown_commit_is_SourceUnavailable(repo):
    path, first, _ = repo
    with pytest.raises(SourceUnavailable):
        NfCoreHistory(path).files_at("fastqc", "0" * 40)


def test_no_history_says_it_has_none():
    history = NoHistory()
    assert history.available is False
    with pytest.raises(SourceUnavailable):
        history.diff("tool", "a", "b")


def test_heads_name_each_modules_newest_commit(repo):
    path, first, second = repo
    heads = NfCoreHistory(path).heads({"fastqc", "star/align"})
    assert heads["star/align"][0] == second and heads["fastqc"][0] == first
    assert heads["star/align"][1].month == 2


def test_a_module_untouched_since_a_newer_pin_has_no_change(repo):
    """Final review, issue 1: the registry pins a repository commit, often newer than the module's
    own last change. Untouched since the pin is no change, whatever its newest commit is."""
    path, first, second = repo
    history = NfCoreHistory(path)
    assert history.changed_since("fastqc", second) is None, "fastqc's last touch is before the pin"
    assert history.changed_since("star/align", second) is None
    sha, at = history.changed_since("star/align", first)
    assert sha == second and at.month == 2


def test_a_pin_the_clone_does_not_know_is_no_change(repo):
    path, _, _ = repo
    assert NfCoreHistory(path).changed_since("fastqc", "0" * 40) is None
