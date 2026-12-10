"""A conversation's turn numbers never go back either (final review, minor 5): it keeps the last
one it gave out, so a message sent after a withdraw never takes the withdrawn one's number, and
so never its job id. No backward compatibility before v0.1.0."""

import sqlalchemy as sa
from alembic import op

revision = "c6f2a9e1d847"
down_revision = "b3e8d1f4a6c2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_conversation", sa.Column("turn_seq", sa.Integer, nullable=False,
                                                  server_default="-1"))
    op.execute("UPDATE agent_conversation c SET turn_seq = t.top FROM "
               "(SELECT conversation_id, max(seq) AS top FROM agent_turn "
               "GROUP BY conversation_id) t WHERE t.conversation_id = c.id")


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
