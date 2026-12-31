"""what sent a run: one key per kind

Revision ID: b8e2d4f61a09
Revises: a6d3f8b2c741
Create Date: 2026-12-31 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b8e2d4f61a09'
down_revision: Union[str, Sequence[str], None] = 'a6d3f8b2c741'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SENDERS = ("analysis", "forge", "registry", "hand")


def upgrade() -> None:
    """Keys and one source, decision 1. An upload says what sent it; an analysis's names the
    analysis and a registry test's its test, each exactly then. An empty analysis was a hand
    upload or a run from before #536: no compatibility is kept for those (operator, 2026-12-31),
    so they become `hand`, naming nothing, rather than being placed by their digest."""
    op.add_column("run_artifact", sa.Column("sent_by", sa.String(16), nullable=False,
                                            server_default="hand"))
    op.add_column("run_artifact", sa.Column("test", sa.String(128), nullable=True))
    op.alter_column("run_artifact", "analysis", existing_type=sa.String(64), nullable=True,
                    server_default=None)
    op.execute("UPDATE run_artifact SET analysis = NULL WHERE analysis = ''")
    op.execute("UPDATE run_artifact SET sent_by = 'analysis' WHERE analysis IS NOT NULL")
    op.create_check_constraint(op.f("ck_run_artifact_sent_by"), "run_artifact",
                               f"sent_by IN ({', '.join(repr(s) for s in SENDERS)})")
    op.create_check_constraint(op.f("ck_run_artifact_analysis_sender"), "run_artifact",
                               "(sent_by = 'analysis') = (analysis IS NOT NULL)")
    op.create_check_constraint(op.f("ck_run_artifact_test_sender"), "run_artifact",
                               "(sent_by = 'registry') = (test IS NOT NULL)")
    op.create_index(op.f("ix_run_artifact_analysis"), "run_artifact", ["analysis"])
    op.create_index(op.f("ix_run_artifact_test"), "run_artifact", ["test"])


def downgrade() -> None:
    op.drop_index(op.f("ix_run_artifact_test"), table_name="run_artifact")
    op.drop_index(op.f("ix_run_artifact_analysis"), table_name="run_artifact")
    for name in ("test_sender", "analysis_sender", "sent_by"):
        op.drop_constraint(op.f(f"ck_run_artifact_{name}"), "run_artifact", type_="check")
    op.execute("UPDATE run_artifact SET analysis = '' WHERE analysis IS NULL")
    op.alter_column("run_artifact", "analysis", existing_type=sa.String(64), nullable=False,
                    server_default="")
    op.drop_column("run_artifact", "test")
    op.drop_column("run_artifact", "sent_by")
