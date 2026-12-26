"""A pipeline is matched to its runs by what runs (audit 3, 2026-12-20).

The column held the digest of the whole document, so reviewing a choice made an earlier run look
like another pipeline's. Old values stay: they match nothing, and their runs are still listed by the
analysis that sent them.

Revision ID: e4b7a2c9f016
Revises: d8e2f4a6b915
"""

import sqlalchemy as sa
from alembic import op

revision = "e4b7a2c9f016"
down_revision = "d8e2f4a6b915"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("run_artifact", "pipeline_digest", new_column_name="run_identity",
                    type_=sa.String(80), existing_type=sa.String(71), existing_nullable=True)


def downgrade() -> None:
    raise NotImplementedError("no backward compatibility before v0.1.0")
