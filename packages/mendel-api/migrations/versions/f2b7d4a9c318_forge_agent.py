"""The forge's agent (forge plan, slice 3): a conversation may be the forge's, the forge's model
calls may be its agent's or a summary, and a proposal holds its conversation. No backward
compatibility before v0.1.0: downgrade refuses."""

import sqlalchemy as sa
from alembic import op

revision = "f2b7d4a9c318"
down_revision = "e5a3c8f1b260"
branch_labels = None
depends_on = None

FORGE = ("analysis", "implementation", "repair", "chat", "review", "agent", "compaction")
BUILDER = ("goal", "family", "chat", "tier4", "agent", "compaction", "gap", "ask", "readback",
           "characterise_family", "characterise")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(repr(v) for v in values)


def upgrade() -> None:
    op.drop_constraint(op.f("ck_agent_conversation_agent"), "agent_conversation", type_="check")
    op.create_check_constraint(op.f("ck_agent_conversation_agent"), "agent_conversation",
                               "agent IN ('builder', 'forge')")
    op.drop_constraint(op.f("ck_ai_invocation_agent_purpose"), "ai_invocation", type_="check")
    op.create_check_constraint(
        op.f("ck_ai_invocation_agent_purpose"), "ai_invocation",
        f"(agent = 'forge' AND purpose IN ({_in(FORGE)})) OR "
        f"(agent = 'builder' AND purpose IN ({_in(BUILDER)}))")
    op.add_column("forge_proposal", sa.Column("conversation_id", sa.String(32), nullable=True))
    op.create_foreign_key("forge_proposal_conversation_id_fkey", "forge_proposal",
                          "agent_conversation", ["conversation_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_forge_proposal_conversation_id", "forge_proposal", ["conversation_id"],
                    unique=True)


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
