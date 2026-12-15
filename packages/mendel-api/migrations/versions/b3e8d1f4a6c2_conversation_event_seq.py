"""A conversation's event numbers never go back (final review of the agent rework): it keeps the
last one it gave out, so the events a deleted turn had (Retry, Withdraw) are never renumbered onto
new ones that a page or a follower has already passed. No backward compatibility before v0.1.0."""

import sqlalchemy as sa
from alembic import op

revision = "b3e8d1f4a6c2"
down_revision = "a7c0e5f3b912"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_conversation", sa.Column("event_seq", sa.Integer, nullable=False,
                                                  server_default="-1"))
    op.execute("UPDATE agent_conversation c SET event_seq = e.top FROM "
               "(SELECT conversation_id, max(seq) AS top FROM agent_event "
               "GROUP BY conversation_id) e WHERE e.conversation_id = c.id")


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
