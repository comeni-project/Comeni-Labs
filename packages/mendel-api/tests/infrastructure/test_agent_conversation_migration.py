"""A build session's conversation becomes its own record (forge plan, slice 0): the session gains
a conversation with **the same id**, and its turns, events and model calls follow it unchanged."""

import os
import subprocess
import sys
from datetime import UTC, datetime

import pytest
from mendel_api_tests.database import migration_database as migration_database
from mendel_api_tests.database import reachable
from support.paths import ROOT as REPOSITORY_ROOT

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

BEFORE = "6d8b7436ebba"
AFTER = "a7c0e5f3b912"  # this migration, not `head`: later shapes move on


def test_a_session_becomes_a_conversation_with_the_same_id(migration_database):
    from sqlalchemy import create_engine, text

    clone_url = migration_database
    clone = create_engine(clone_url)
    package = REPOSITORY_ROOT / "packages" / "mendel-api"
    env = dict(os.environ, MENDEL_DATABASE_URL=clone_url.render_as_string(hide_password=False))

    def migrate(verb, target):
        done = subprocess.run([sys.executable, "-m", "alembic", verb, target], cwd=package,
                              env=env, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr

    def rows(sql):
        with clone.connect() as connection:
            return [tuple(r) for r in connection.execute(text(sql)).all()]

    try:
        migrate("upgrade", BEFORE)
        now = datetime.now(UTC)
        with clone.begin() as c:
            c.execute(text(
                "INSERT INTO pipeline_draft (id, who, name, graph, updated_at) "
                "VALUES ('d1', 'ana', 'old', '{\"nodes\": [], \"edges\": []}', :at)"), {"at": now})
            c.execute(text(
                "INSERT INTO pipeline_authoring_session (id, draft_id, blueprint, "
                "registry_digest, row_version, who, created_at, updated_at, mode) "
                "VALUES ('s1', 'd1', '{}', '', 4, 'ana', :at, :at, 'ask_first')"), {"at": now})
            for seq, role in ((0, "person"), (1, "assistant")):
                c.execute(text(
                    "INSERT INTO pipeline_authoring_turn (session_id, seq, role, state, text, "
                    "base_revision, at) VALUES ('s1', :q, :r, 'answered', '', 0, :at)"),
                    {"q": seq, "r": role, "at": now})
            for seq, turn in ((0, 0), (1, 1), (2, 1)):
                c.execute(text(
                    "INSERT INTO agent_event (session_id, seq, turn_seq, kind, body, at) "
                    "VALUES ('s1', :q, :t, 'text', '{}', :at)"), {"q": seq, "t": turn, "at": now})
            c.execute(text(
                "INSERT INTO ai_invocation (id, agent, purpose, model, provider, prompt_id, "
                "prompt_version, prompt_digest, input_digests, state, failure_code, started_at, "
                "session_id) VALUES ('i1', 'builder', 'agent', 'm', 'p', 'x', 'v', 'd', '{}', "
                "'succeeded', '', :at, 's1')"), {"at": now})

        migrate("upgrade", AFTER)

        assert rows("SELECT id, agent, mode, who FROM agent_conversation") == [
            ("s1", "builder", "ask_first", "ana")]
        assert rows("SELECT conversation_id FROM pipeline_authoring_session") == [("s1",)]
        assert rows("SELECT conversation_id, seq FROM agent_turn ORDER BY seq") == [
            ("s1", 0), ("s1", 1)]
        assert rows("SELECT conversation_id, seq FROM agent_event ORDER BY seq") == [
            ("s1", 0), ("s1", 1), ("s1", 2)]
        assert rows("SELECT conversation_id FROM ai_invocation") == [("s1",)]
        columns = {r[0] for r in rows("SELECT column_name FROM information_schema.columns "
                                      "WHERE table_name = 'pipeline_authoring_session'")}
        assert "mode" not in columns
        assert rows("SELECT to_regclass('pipeline_authoring_turn')") == [(None,)]
    finally:
        clone.dispose()
