"""Proposals hold pieces, not nf-core modules (forge plan for #524, slice 1): every module path
becomes a `tool:` ref, and a proposal's tool becomes its subject."""

import os
import subprocess
import sys
from datetime import UTC, datetime

import pytest
from mendel_api_tests.database import migration_database as migration_database
from mendel_api_tests.database import reachable
from support.paths import ROOT as REPOSITORY_ROOT

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

BEFORE = "f2b7d4a9c318"
AFTER = "a7c3e9d1f420"


def test_a_proposals_modules_become_tool_refs(migration_database):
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
            c.execute(text(
                "INSERT INTO forge_proposal (id, tool, reason, state, depends_on, opened_by, "
                "opened_at, row_version) VALUES ('p1', 'star', '{\"kind\": \"import\"}', "
                "'reviewing', '[]', 'ana', :at, 1)"), {"at": now})
            c.execute(text("INSERT INTO forge_proposal_module (proposal, module, position) "
                           "VALUES ('p1', 'star/align', 0)"))
            c.execute(text(
                "INSERT INTO forge_proposal_item (proposal, module, item, piece, status, "
                "current_n) VALUES ('p1', 'star/align', 'contract:input:reads', 'contract', "
                "'proposed', 1)"))
            c.execute(text(
                "INSERT INTO forge_proposal_revision (proposal, module, item, n, piece, move, "
                "actor, value, at) VALUES ('p1', 'star/align', 'contract:input:reads', 1, "
                "'contract', 'draft', 'ai', '{}', :at)"), {"at": now})
        migrate(AFTER)
        assert rows("SELECT id, subject FROM forge_proposal") == [("p1", "star")]
        assert rows("SELECT proposal, ref, position FROM forge_proposal_piece") == [
            ("p1", "tool:star/align", 0)]
        assert rows("SELECT ref, item, piece FROM forge_proposal_item") == [
            ("tool:star/align", "contract:input:reads", "contract")]
        assert rows("SELECT ref, item FROM forge_proposal_revision") == [
            ("tool:star/align", "contract:input:reads")]
        assert rows("SELECT to_regclass('forge_proposal_module')") == [(None,)]
    finally:
        clone.dispose()
