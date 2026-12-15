"""Agent conversations become events (step 2 of the agent rework): `agent_event` holds each
conversation's record, and every turn's old `blocks` are converted into it, then dropped.

The conversion is `mendel_api.migration_data.agent_events_v1`, which reads the blocks' stored
JSON. No backward compatibility before v0.1.0: downgrade refuses; restore a verified backup."""

import json
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import context, op

revision = "c5dc49877cf5"
down_revision = "f3a8c1d6e290"
branch_labels = None
depends_on = None

KINDS = ("said", "text", "thought", "tool_call", "tool_result", "card", "compaction", "usage",
         "turn_end")


def upgrade() -> None:
    op.create_table(
        "agent_event",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("session_id", sa.String(32),
                  sa.ForeignKey("pipeline_authoring_session.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("seq", sa.Integer, nullable=False),
        sa.Column("turn_seq", sa.Integer, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("body", sa.dialects.postgresql.JSONB, nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"kind IN ({', '.join(repr(k) for k in KINDS)})",
                           name=op.f("ck_agent_event_kind")),
    )
    op.create_index("ix_agent_event_session_id", "agent_event", ["session_id"])
    op.create_index("ix_agent_event_order", "agent_event", ["session_id", "seq"], unique=True)
    if not context.is_offline_mode():
        from mendel_api.migration_data.agent_events_v1 import events_of_turn

        conn = op.get_bind()
        rows = conn.execute(sa.text(
            "SELECT session_id, seq, role, text, blocks, at FROM pipeline_authoring_turn "
            "ORDER BY session_id, seq")).all()
        counters: dict[str, int] = {}
        for session_id, seq, role, text, blocks, at in rows:
            for event in events_of_turn(role=role, seq=seq, text=text or "",
                                        blocks=list(blocks or [])):
                counters[session_id] = counters.get(session_id, -1) + 1
                kind, turn = event.pop("kind"), event.pop("turn")
                conn.execute(sa.text(
                    "INSERT INTO agent_event (session_id, seq, turn_seq, kind, body, at) "
                    "VALUES (:s, :q, :t, :k, CAST(:b AS jsonb), :a)"),
                    {"s": session_id, "q": counters[session_id], "t": turn, "k": kind,
                     "b": json.dumps(event), "a": at or datetime.now(UTC)})
    op.drop_column("pipeline_authoring_turn", "blocks")


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
