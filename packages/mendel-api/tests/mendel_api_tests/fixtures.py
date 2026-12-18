"""Fixtures shared by `mendel-api`'s and `mendel-agent`'s tests: each package's `conftest.py`
imports them all (#660), since the agent's tests run against the same database and settings."""

import pytest
from support.paths import ROOT as REPOSITORY_ROOT

from mendel_api_tests.building import authoring_case as authoring_case
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import truncate


@pytest.fixture
def clean_invocations():
    """Start each requested scenario with empty invocation-related tables.

    PostgreSQL requires these tables in one TRUNCATE because their foreign keys use RESTRICT.
    Pipeline-authoring turns reference the shared `ai_invocation` table. Any new table
    referencing these rows must join the truncation list.
    """
    from mendel_api.db import session_scope

    tables = (
        "ai_invocation, agent_turn"
    )
    with session_scope() as session:
        session.execute(truncate(f"TRUNCATE TABLE {tables}"))
    yield


@pytest.fixture
def broken_registry_copy(tmp_path):
    """A copy of the repository's registry that a test can break one field at a time.

    The copy is made once and mutated in place, so two calls break two fields of one registry.
    """
    import shutil
    from pathlib import Path

    root = REPOSITORY_ROOT

    def _break(relative: str, was: str, now: str) -> Path:
        copy = tmp_path / "registry"
        if not copy.exists():
            shutil.copytree(root / "registry", copy, ignore=shutil.ignore_patterns(".git"))
        contract = copy / relative
        text = contract.read_text()
        assert was in text, f"{relative} does not contain {was!r} — the fixture is stale"
        contract.write_text(text.replace(was, now))
        return copy

    return _break


@pytest.fixture
def clean_settings():
    """An empty `installation_setting` around each test. Nothing references it, so it truncates
    alone."""
    from mendel_api.db import session_scope

    with session_scope() as session:
        session.execute(truncate("TRUNCATE TABLE installation_setting"))
    yield


class _MemoryStore:
    def __init__(self):
        self.rows = {}

    def values(self):
        return dict(self.rows)

    def put(self, key, value, by):
        self.rows[key] = value


@pytest.fixture(autouse=True)
def settings_in_memory(request, monkeypatch):
    """Isolate installation settings in memory unless the test uses `real_settings`.

    Model access consults this store. Starting empty lets environment-configured model tests
    run without database access or settings left by another case. Yield the store so a test
    can explicitly configure an installation value.
    """
    if request.node.get_closest_marker("real_settings"):
        yield None
        return
    from mendel_api.services import installation

    store = _MemoryStore()
    monkeypatch.setattr(installation, "_store", lambda: store)
    yield store


@pytest.fixture(autouse=True, scope="session")
def composed_agent():
    """The agent composed in, as the app and workers compose it (#660): a test may call a
    service that reaches the agent without importing the app."""
    from mendel_agent.hook import BuilderAgent
    from mendel_api import agent_hook

    agent_hook.register(BuilderAgent())


@pytest.fixture(autouse=True)
def fake_agent_redis(monkeypatch):
    """The agent record publishes on Redis (best effort); tests publish to an in-memory one."""
    from fakeredis import FakeRedis
    from mendel_api.services import agent_record as record

    fake = FakeRedis(decode_responses=True)
    monkeypatch.setattr(record, "redis", lambda: fake)
    return fake


@pytest.fixture(autouse=True)
def unsigned_registry_runs(monkeypatch):
    """The tests' registry is the repository's checkout, which nothing signed: its code runs as
    a developer's does, under `warn` (#661). A test of the signature itself sets its own mode."""
    from mendel_api.settings import settings

    monkeypatch.setattr(settings, "registry_signatures", "warn")
