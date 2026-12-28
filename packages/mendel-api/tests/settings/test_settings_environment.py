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
