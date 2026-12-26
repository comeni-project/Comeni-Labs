"""A draft is built by the engine alone: the stamps a drawn draft carried go (audit 1, task 13).

Revision ID: d7f1c3a9e520
Revises: c5e8d2a71f94
"""

from alembic import op

revision = "d7f1c3a9e520"
down_revision = "c5e8d2a71f94"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("pipeline_draft", "provenance")


def downgrade() -> None:
    raise NotImplementedError("no backward compatibility before v0.1.0")
