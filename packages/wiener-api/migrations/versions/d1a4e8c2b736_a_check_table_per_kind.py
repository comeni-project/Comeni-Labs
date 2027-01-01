"""a check table per kind: places' checks held to their place, sources' in their own table

Revision ID: d1a4e8c2b736
Revises: c3f9a1d7e542
Create Date: 2026-12-31 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd1a4e8c2b736'
down_revision: Union[str, Sequence[str], None] = 'c3f9a1d7e542'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Keys and one source: `runner_check` held the checks of places and of cloud data sources,
    the latter keyed `source:<name>`. Sources' checks move to their own table under their own
    names; a place's check is then held to its place, and one naming no place goes."""
    op.create_table(
        "source_check",
        sa.Column("lab_id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(40), primary_key=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("problems", sa.JSON().with_variant(sa.dialects.postgresql.JSONB(), "postgresql"),
                  nullable=False),
    )
    op.execute("INSERT INTO source_check (lab_id, name, checked_at, problems) "
               "SELECT lab_id, substr(name, 8), checked_at, problems FROM runner_check "
               "WHERE name LIKE 'source:%'")
    op.execute("DELETE FROM runner_check WHERE name LIKE 'source:%' OR NOT EXISTS (SELECT 1 FROM "
               "runner WHERE runner.lab_id = runner_check.lab_id AND runner.name = runner_check.name)")
    op.create_foreign_key("fk_runner_check_runner", "runner_check", "runner", ["lab_id", "name"],
                          ["lab_id", "name"], ondelete="CASCADE")


def downgrade() -> None:
    op.drop_constraint("fk_runner_check_runner", "runner_check", type_="foreignkey")
    op.execute("INSERT INTO runner_check (lab_id, name, checked_at, problems) "
               "SELECT lab_id, 'source:' || name, checked_at, problems FROM source_check")
    op.drop_table("source_check")
