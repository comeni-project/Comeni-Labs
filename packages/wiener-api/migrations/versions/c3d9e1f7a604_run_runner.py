"""a run records which runner launches it (#618)

Revision ID: c3d9e1f7a604
Revises: b7e3a9c1d520
Create Date: 2026-12-06 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c3d9e1f7a604'
down_revision: Union[str, Sequence[str], None] = 'b7e3a9c1d520'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Every run so far ran on this machine, so they read `local`."""
    op.add_column("run", sa.Column("runner", sa.String(length=40), nullable=False,
                                   server_default="local"))


def downgrade() -> None:
    op.drop_column("run", "runner")
