"""A conversation is its own record (forge plan, slice 0): `agent_conversation` owns the turns
(`pipeline_authoring_turn` becomes `agent_turn`) and the events, and holds the mode. A build
session points at its conversation; a forge proposal will too.

**Each existing session's conversation keeps the session's id**, so model-call rows, Redis channels
and provider cache keys made before the move still name it. No backward compatibility before
v0.1.0: downgrade refuses; restore a verified backup."""

import sqlalchemy as sa
from alembic import op

revision = "a7c0e5f3b912"
down_revision = "6d8b7436ebba"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_conversation",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("agent", sa.String(16), nullable=False),
        sa.Column("mode", sa.String(16), nullable=False, server_default="review_after"),
        sa.Column("row_version", sa.Integer, nullable=False),
        sa.Column("who", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("agent IN ('builder')", name=op.f("ck_agent_conversation_agent")),
        sa.CheckConstraint("mode IN ('review_after', 'ask_first')",
                           name=op.f("ck_agent_conversation_mode")),
    )
    op.create_index("ix_agent_conversation_agent", "agent_conversation", ["agent"])
    op.execute("INSERT INTO agent_conversation (id, agent, mode, row_version, who, created_at) "
               "SELECT id, 'builder', mode, 1, who, created_at FROM pipeline_authoring_session")

    op.add_column("pipeline_authoring_session",
                  sa.Column("conversation_id", sa.String(32), nullable=True))
    op.execute("UPDATE pipeline_authoring_session SET conversation_id = id")
    op.alter_column("pipeline_authoring_session", "conversation_id", nullable=False)
    op.create_foreign_key("pipeline_authoring_session_conversation_id_fkey",
                          "pipeline_authoring_session", "agent_conversation",
                          ["conversation_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_pipeline_authoring_session_conversation_id", "pipeline_authoring_session",
                    ["conversation_id"], unique=True)
    op.drop_constraint(op.f("ck_pipeline_authoring_session_mode"), "pipeline_authoring_session",
                       type_="check")
    op.drop_column("pipeline_authoring_session", "mode")

    # The turns: renamed, and keyed on the conversation (same values).
    op.rename_table("pipeline_authoring_turn", "agent_turn")
    op.drop_constraint("pipeline_authoring_turn_session_id_fkey", "agent_turn", type_="foreignkey")
    op.alter_column("agent_turn", "session_id", new_column_name="conversation_id")
    op.create_foreign_key("agent_turn_conversation_id_fkey", "agent_turn", "agent_conversation",
                          ["conversation_id"], ["id"], ondelete="RESTRICT")
    op.execute("ALTER TABLE agent_turn RENAME CONSTRAINT pipeline_authoring_turn_pkey "
               "TO agent_turn_pkey")
    op.execute("ALTER TABLE agent_turn RENAME CONSTRAINT pipeline_authoring_turn_ai_invocation_id_fkey "
               "TO agent_turn_ai_invocation_id_fkey")
    op.execute("ALTER TABLE agent_turn RENAME CONSTRAINT ck_pipeline_authoring_turn_role "
               "TO ck_agent_turn_role")
    op.execute("ALTER TABLE agent_turn RENAME CONSTRAINT ck_pipeline_authoring_turn_state "
               "TO ck_agent_turn_state")
    op.execute("ALTER SEQUENCE pipeline_authoring_turn_id_seq RENAME TO agent_turn_id_seq")
    for old, new in (("ix_pipeline_authoring_turn_session_id", "ix_agent_turn_conversation_id"),
                     ("ix_pipeline_authoring_turn_state", "ix_agent_turn_state"),
                     ("ix_pipeline_authoring_turn_at", "ix_agent_turn_at"),
                     ("ix_pipeline_authoring_turn_order", "ix_agent_turn_order")):
        op.execute(f"ALTER INDEX {old} RENAME TO {new}")

    # The events.
    op.drop_constraint("agent_event_session_id_fkey", "agent_event", type_="foreignkey")
    op.alter_column("agent_event", "session_id", new_column_name="conversation_id")
    op.create_foreign_key("agent_event_conversation_id_fkey", "agent_event", "agent_conversation",
                          ["conversation_id"], ["id"], ondelete="RESTRICT")
    op.execute("ALTER INDEX ix_agent_event_session_id RENAME TO ix_agent_event_conversation_id")

    # The model calls: no foreign key, as before (a deleted conversation keeps its audit rows).
    op.alter_column("ai_invocation", "session_id", new_column_name="conversation_id")
    op.execute("ALTER INDEX ix_ai_invocation_session_id RENAME TO ix_ai_invocation_conversation_id")


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
