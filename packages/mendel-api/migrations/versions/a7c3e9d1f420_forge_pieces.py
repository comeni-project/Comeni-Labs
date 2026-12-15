"""Proposals hold pieces, not nf-core modules (forge plan for #524, slice 1): a module path
becomes a `tool:` ref (`tool:star/align`), in its own column `ref` since `piece` already names an
item's part, and a proposal's `tool` becomes its `subject`. No backward compatibility before
v0.1.0: downgrade refuses."""

from alembic import op

revision = "a7c3e9d1f420"
down_revision = "f2b7d4a9c318"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("forge_proposal", "tool", new_column_name="subject")
    op.execute("ALTER INDEX ix_forge_proposal_tool RENAME TO ix_forge_proposal_subject")

    op.rename_table("forge_proposal_module", "forge_proposal_piece")
    op.alter_column("forge_proposal_piece", "module", new_column_name="ref")
    op.execute("ALTER TABLE forge_proposal_piece RENAME CONSTRAINT forge_proposal_module_pkey "
               "TO forge_proposal_piece_pkey")
    op.execute("ALTER TABLE forge_proposal_piece RENAME CONSTRAINT "
               "forge_proposal_module_proposal_fkey TO forge_proposal_piece_proposal_fkey")

    for table in ("forge_proposal_item", "forge_proposal_revision"):
        op.alter_column(table, "module", new_column_name="ref")
    for table in ("forge_proposal_piece", "forge_proposal_item", "forge_proposal_revision"):
        op.execute(f"UPDATE {table} SET ref = 'tool:' || ref")
    op.drop_index("ix_forge_proposal_revision_once", table_name="forge_proposal_revision")
    op.create_index("ix_forge_proposal_revision_once", "forge_proposal_revision",
                    ["proposal", "ref", "item", "n"], unique=True)


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
