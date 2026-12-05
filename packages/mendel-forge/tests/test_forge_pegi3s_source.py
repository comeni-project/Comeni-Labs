"""`Pegi3sSource` against a local git repository in pegi3s's layout: no network in tests (#65)."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from mendel_forge.pegi3s import Pegi3sSource
from mendel_forge.source import SHIPS_MODULE

FIXTURES = Path(__file__).parent / "fixtures" / "pegi3s"


def _git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", "-C", str(repo), *args], check=True, env=env,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def upstream(tmp_path) -> Path:
    repo = tmp_path / "dockerfiles"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "master")
    _git(repo, "config", "uploadpack.allowFilter", "true")
    shutil.copytree(FIXTURES / "metadata", repo / "metadata")
    (repo / "mafft" / "7.526").mkdir(parents=True)
    (repo / "mafft" / "7.526" / "Dockerfile").write_text("FROM debian\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "tools")
    return repo


def _modules(upstream: Path, cache: Path) -> dict:
    source = Pegi3sSource(upstream.as_uri())
    return {m.path: m for m in source.modules(source.sync(cache))}


def test_sync_reads_only_the_metadata(upstream, tmp_path):
    snapshot = Pegi3sSource(upstream.as_uri()).sync(tmp_path / "cache")
    assert snapshot.source == "pegi3s"
    assert snapshot.commit == _git(upstream, "rev-parse", "HEAD")
    assert (snapshot.root / "metadata" / "metadata.json").is_file()
    assert not (snapshot.root / "mafft").exists()


def test_each_tool_is_read_as_pegi3s_states_it(upstream, tmp_path):
    modules = _modules(upstream, tmp_path / "cache")
    assert sorted(modules) == ["fastqc", "mafft", "oldtool"]
    mafft = modules["mafft"]
    assert mafft.source == "pegi3s" and mafft.name == "mafft"
    assert mafft.description == "Sequence alignment"
    assert mafft.tool_version == "7.526"
    assert mafft.containers == ["pegi3s/mafft:7.526"]
    assert mafft.formats_in == ["fasta"]
    assert mafft.formats_out == [], "pegi3s does not say what a tool writes"
    assert mafft.tools[0].homepage == "https://gitlab.com/sysimm/mafft"
    assert mafft.tools[0].documentation == "https://mafft.cbrc.jp/alignment/server/"
    assert mafft.label is None, "no longer a preview"


def test_topics_come_from_its_categories_and_their_parents(upstream, tmp_path):
    modules = _modules(upstream, tmp_path / "cache")
    assert "multiple sequence alignment" in modules["mafft"].keywords
    assert "sequence analysis" in modules["mafft"].keywords
    assert modules["mafft"].topics == ["alignment"]
    assert modules["fastqc"].topics == ["quality control"]
    assert modules["oldtool"].topics == []


def test_only_named_formats_are_kept(upstream, tmp_path):
    """`fastq1` and `fastq_gz2` name a format; `input` and `config` do not and are not guessed."""
    assert _modules(upstream, tmp_path / "cache")["fastqc"].formats_in == ["fastq"]


def test_a_tool_pegi3s_marks_unusable_carries_the_problem(upstream, tmp_path):
    modules = _modules(upstream, tmp_path / "cache")
    assert [p.code for p in modules["oldtool"].problems] == ["MF0534"]
    assert "Unusable" in modules["oldtool"].problems[0].says
    assert modules["mafft"].problems == []


def test_pegi3s_ships_no_module_to_forge_from():
    assert "nf-core" in SHIPS_MODULE and "pegi3s" not in SHIPS_MODULE
