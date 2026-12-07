"""each runner's last check (#618)

Revision ID: d8e2f4a6b915
Revises: c3d9e1f7a604
Create Date: 2026-12-07 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision: str = 'd8e2f4a6b915'
down_revision: Union[str, Sequence[str], None] = 'c3d9e1f7a604'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "runner_check",
        sa.Column("lab_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("problems", JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("lab_id", "name"),
    )


def downgrade() -> None:
    op.drop_table("runner_check")
