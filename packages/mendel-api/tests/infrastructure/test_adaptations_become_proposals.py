"""Adaptations become proposals at the cut-over (forge plan, slice 2a): items and revisions kept,
questions dropped, phases mapped, test runs and pull requests re-pointed."""

import os
import subprocess
import sys
from datetime import UTC, datetime

import pytest
from mendel_api_tests.database import migration_database as migration_database
from mendel_api_tests.database import reachable
from support.paths import ROOT as REPOSITORY_ROOT

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

BEFORE = "d81e4a2c7f93"
AFTER = "e5a3c8f1b260"


def test_an_adaptation_becomes_a_proposal_with_its_decisions(migration_database):
    from sqlalchemy import create_engine, text

    clone = create_engine(migration_database)
    package = REPOSITORY_ROOT / "packages" / "mendel-api"
    env = dict(os.environ,
               MENDEL_DATABASE_URL=migration_database.render_as_string(hide_password=False))

    def migrate(target):
        done = subprocess.run([sys.executable, "-m", "alembic", "upgrade", target], cwd=package,
                              env=env, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr

    def rows(sql):
        with clone.connect() as c:
            return [tuple(r) for r in c.execute(text(sql)).all()]

    try:
        migrate(BEFORE)
        now = datetime.now(UTC)
        with clone.begin() as c:
            for aid, path, phase, reforge, gone in (
                    ("a1", "star/align", "reviewing", "nf-core/star/align@2.7.11b", None),
                    ("a2", "bwa/mem", "assembled", None, now)):
                c.execute(text(
                    "INSERT INTO forge_adaptation (id, source, path, version, base, reforge, "
                    "phase, depends_on, started_by, started_at, abandoned_at) VALUES (:i, "
                    "'nf-core', :p, '1', 'b', :r, :ph, '[]', 'ana', :at, :g)"),
                    {"i": aid, "p": path, "ph": phase, "r": reforge, "at": now, "g": gone})
            for item, piece, move in (("contract:input:reads", "contract", "draft"),
                                      ("questions:role", "questions", "answer")):
                c.execute(text(
                    "INSERT INTO forge_item (adaptation, item, piece, status, current_n) "
                    "VALUES ('a1', :i, :p, 'proposed', 1)"), {"i": item, "p": piece})
                c.execute(text(
                    "INSERT INTO forge_revision (adaptation, item, n, piece, move, actor, value, "
                    "at) VALUES ('a1', :i, 1, :p, :m, 'ai', '{}', :at)"),
                    {"i": item, "p": piece, "m": move, "at": now})
            c.execute(text(
                "INSERT INTO forge_test_run (adaptation, attempt, name, digest, state, "
                "started_at, heard_at) VALUES ('a1', 1, 't', 'd', 'passed', :at, :at)"),
                {"at": now})
        migrate(AFTER)
        assert rows("SELECT id, tool, reason->>'kind', state FROM forge_proposal ORDER BY id") \
            == [("a1", "star", "recreate", "reviewing"), ("a2", "bwa", "import", "closed")]
        assert rows("SELECT proposal, module, item FROM forge_proposal_item") == [
            ("a1", "star/align", "contract:input:reads")]
        assert rows("SELECT count(*) FROM forge_proposal_revision") == [(1,)]
        assert rows("SELECT proposal, kind FROM forge_proposal_event ORDER BY proposal, seq") \
            == [("a1", "opened"), ("a2", "opened"), ("a2", "closed")]
        assert rows("SELECT proposal FROM forge_test_run") == [("a1",)]
        assert rows("SELECT to_regclass('forge_adaptation')") == [(None,)]
    finally:
        clone.dispose()
