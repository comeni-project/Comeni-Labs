"""Adaptations become proposals (forge plan, slice 2a, the cut-over).

Each adaptation becomes a proposal with one module, its path: `recreate` when it re-forged a
registry contract, else `import`. Its items and revisions are copied as they are, with the
module; `questions:` items go (questions are asked in the chat now). Its phase maps onto the
proposal's state: merged stays merged, in review stays in review, an abandoned one is closed, and
anything else waits for review (an assembly or a test result of the old flow is not carried: it
is assembled and tested again). Test runs and pull requests keep their rows, pointed at the
proposal with the same id.

**Dropped**: the forge chat (`forge_message`), its step log (`forge_step`) and the AI's review
comments (`forge_review`). The record of who proposed and who decided each item is the revisions,
which are kept. No backward compatibility before v0.1.0: downgrade refuses.
"""

import sqlalchemy as sa
from alembic import op

revision = "e5a3c8f1b260"
down_revision = "d81e4a2c7f93"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        INSERT INTO forge_proposal (id, tool, reason, state, depends_on, opened_by, opened_at,
                                    row_version, pull_request)
        SELECT a.id, split_part(a.path, '/', 1),
               CASE WHEN a.reforge IS NULL THEN '{"kind": "import"}'::jsonb
                    ELSE '{"kind": "recreate"}'::jsonb END,
               CASE WHEN a.phase = 'merged' THEN 'merged'
                    WHEN a.abandoned_at IS NOT NULL THEN 'closed'
                    WHEN a.phase = 'in_review' THEN 'in_review'
                    ELSE 'reviewing' END,
               COALESCE(a.depends_on, '[]'::jsonb), a.started_by, a.started_at, 1,
               (SELECT max(p.number) FROM forge_pull_request p
                WHERE p.adaptation = a.id AND p.state IN ('open', 'merged'))
        FROM forge_adaptation a""")
    op.execute("""
        INSERT INTO forge_proposal_module (proposal, module, position)
        SELECT id, path, 0 FROM forge_adaptation""")
    op.execute("""
        INSERT INTO forge_proposal_item (proposal, module, item, piece, status, current_n)
        SELECT i.adaptation, a.path, i.item, i.piece, i.status, i.current_n
        FROM forge_item i JOIN forge_adaptation a ON a.id = i.adaptation
        WHERE i.piece <> 'questions'""")
    op.execute("""
        INSERT INTO forge_proposal_revision (proposal, module, item, n, piece, move, actor, value,
                                             because, invocation, by, at)
        SELECT r.adaptation, a.path, r.item, r.n, r.piece, r.move, r.actor, r.value, r.because,
               r.invocation, r.by, r.at
        FROM forge_revision r JOIN forge_adaptation a ON a.id = r.adaptation
        WHERE r.piece <> 'questions'""")
    op.execute("""
        INSERT INTO forge_proposal_event (proposal, seq, kind, data, by, at)
        SELECT id, 0, 'opened', jsonb_build_object('reason',
               CASE WHEN reforge IS NULL THEN 'import' ELSE 'recreate' END,
               'modules', jsonb_build_array(path), 'from', 'adaptation'), started_by, started_at
        FROM forge_adaptation""")
    op.execute("""
        INSERT INTO forge_proposal_event (proposal, seq, kind, data, by, at)
        SELECT id, 1, 'closed', '{"why": "abandoned as an adaptation"}'::jsonb, NULL,
               abandoned_at
        FROM forge_adaptation WHERE abandoned_at IS NOT NULL AND phase <> 'merged'""")
    for table in ("forge_test_run", "forge_pull_request"):
        op.drop_constraint(f"{table}_adaptation_fkey", table, type_="foreignkey")
        op.alter_column(table, "adaptation", new_column_name="proposal")
        op.create_foreign_key(f"{table}_proposal_fkey", table, "forge_proposal", ["proposal"],
                              ["id"], ondelete="RESTRICT")
        op.execute(f"ALTER INDEX ix_{table}_adaptation RENAME TO ix_{table}_proposal")
    for table in ("forge_review", "forge_step", "forge_message", "forge_revision", "forge_item",
                  "forge_adaptation"):
        op.drop_table(table)


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
