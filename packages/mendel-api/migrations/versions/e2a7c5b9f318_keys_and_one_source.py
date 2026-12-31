"""Keys and one source in Mendel: dead columns gone, model calls held by key, the forge's copies
replaced by their owners, the drawing comparison gone (keys and one source, decision 3).

Revision ID: e2a7c5b9f318
Revises: d7f1c3a9e520
"""

import sqlalchemy as sa
from alembic import op

revision = "e2a7c5b9f318"
down_revision = "d7f1c3a9e520"
branch_labels = None
depends_on = None

FAMILIES = ("input", "want", "fact", "producer", "parameter", "review", "asked", "role",
            "exclusion", "source", "optional_input", "whole")
"""Every decision family's revision table, spelled out, not imported."""

INVOKED = (("pipeline_observation", "invocation_id"), ("rule_proposal", "invocation"),
           ("forge_proposal_revision", "invocation"))


def upgrade() -> None:
    # Never written: no caller passed a turn or a proposal to a decision.
    for family in FAMILIES:
        op.drop_column(f"pipeline_{family}_revision", "turn_id")
        op.drop_column(f"pipeline_{family}_revision", "proposal_id")

    # Each names a model call by key. Invocations are never deleted, so a dangling id is an old
    # mistake: cleared, then held.
    for table, column in INVOKED:
        op.execute(f"UPDATE {table} SET {column} = NULL WHERE {column} IS NOT NULL AND NOT EXISTS "
                   f"(SELECT 1 FROM ai_invocation WHERE ai_invocation.id = {table}.{column})")
        op.create_foreign_key(f"{table}_{column}_fkey", table, "ai_invocation", [column], ["id"],
                              ondelete="RESTRICT")

    # A proposal's dependencies, as rows held to the proposals they name, in their order.
    op.create_table(
        "forge_proposal_dependency",
        sa.Column("proposal", sa.String(32),
                  sa.ForeignKey("forge_proposal.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("depends_on", sa.String(32),
                  sa.ForeignKey("forge_proposal.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("position", sa.Integer, nullable=False),
    )
    # One statement, so the migration renders as SQL too: each id it named that is a proposal, not
    # itself, once, in the order given.
    op.execute("""
        INSERT INTO forge_proposal_dependency (proposal, depends_on, position)
        SELECT p.id, d.value, MIN(d.n) - 1
        FROM forge_proposal p,
             jsonb_array_elements_text(p.depends_on::jsonb) WITH ORDINALITY AS d(value, n)
        WHERE d.value <> p.id AND EXISTS (SELECT 1 FROM forge_proposal q WHERE q.id = d.value)
        GROUP BY p.id, d.value
    """)
    op.drop_column("forge_proposal", "depends_on")
    # Its pull request is `forge_pull_request`'s.
    op.drop_column("forge_proposal", "pull_request")

    # A draft with no build cannot be the same as what was kept: it reads as not kept, never as up
    # to date, before the drawing it was compared by goes.
    op.execute("UPDATE pipeline_draft SET kept_at = NULL, kept_build = NULL, kept_runs = NULL, "
               "kept_digest = NULL WHERE build_identity IS NULL")
    op.drop_column("pipeline_draft", "kept_graph")


def downgrade() -> None:
    raise NotImplementedError("no backward compatibility before v0.1.0")
