"""Samples on a forge proposal (forge plan for #524, slice 4): a public file kept by its
fingerprint, or a person's own file recorded where it lies under a data root, never copied. No
backward compatibility before v0.1.0: downgrade refuses."""

import sqlalchemy as sa
from alembic import op

revision = "b3d9f1e7a250"
down_revision = "a7c3e9d1f420"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "forge_proposal_sample",
        sa.Column("proposal", sa.String(32), sa.ForeignKey("forge_proposal.id",
                                                           ondelete="RESTRICT"), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("origin", sa.String(8), nullable=False),
        sa.Column("case", sa.String(64), nullable=True),
        sa.Column("name", sa.String(255), nullable=True),
        sa.Column("root", sa.Text(), nullable=True),
        sa.Column("relative", sa.Text(), nullable=True),
        sa.Column("marked_by", sa.String(128), nullable=False),
        sa.Column("marked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("proposal", "digest"),
        sa.CheckConstraint("origin IN ('public', 'person')",
                           name=op.f("ck_forge_proposal_sample_origin")),
    )


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
