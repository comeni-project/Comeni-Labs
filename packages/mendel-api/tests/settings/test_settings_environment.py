"""Settings read from the environment say what is wrong with it (audit 5)."""

import logging

import pytest
from mendel_api.settings import Settings


def test_a_misspelled_mendel_variable_is_named_at_start(monkeypatch, caplog):
    monkeypatch.setenv("MENDEL_MCP_TOKN", "x")
    with caplog.at_level(logging.WARNING):
        Settings()
    assert "MENDEL_MCP_TOKN is not a setting" in caplog.text


def test_a_non_integer_ai_concurrency_names_the_variable(monkeypatch):
    monkeypatch.setenv("COMENI_AI_MAX_CONCURRENT_JOBS", "two")
    with pytest.raises(ValueError, match="COMENI_AI_MAX_CONCURRENT_JOBS"):
        Settings()


def test_the_forge_stays_off_without_git_and_says_why(monkeypatch, tmp_path, caplog):
    """The release image has no git (the forge commits to registries and fetches modules with it):
    switched on there, the forge stays off and the log says it needs a source install."""
    from mendel_api.settings import Settings

    monkeypatch.setenv("COMENI_FORGE", "on")
    monkeypatch.setenv("PATH", str(tmp_path / "nowhere"))
    with caplog.at_level("WARNING"):
        assert Settings().forge is False
    assert "git" in caplog.text and "source install" in caplog.text


def test_the_forge_switches_on_where_git_is(monkeypatch, tmp_path):
    from mendel_api.settings import Settings

    git = tmp_path / "bin" / "git"
    git.parent.mkdir()
    git.write_text("#!/bin/sh\n")
    git.chmod(0o755)
    monkeypatch.setenv("COMENI_FORGE", "on")
    monkeypatch.setenv("PATH", str(git.parent))
    assert Settings().forge is True
