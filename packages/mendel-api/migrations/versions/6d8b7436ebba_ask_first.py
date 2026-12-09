"""*Ask first* (step 2, slice 5 of the agent rework): a turn can wait on the person
(`waiting`), and a conversation has a mode (`review_after`, the default, or `ask_first`)."""

import sqlalchemy as sa
from alembic import op

revision = "6d8b7436ebba"
down_revision = "f49a7f69fc75"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_pipeline_authoring_turn_state"), "pipeline_authoring_turn",
                       type_="check")
    op.create_check_constraint(op.f("ck_pipeline_authoring_turn_state"), "pipeline_authoring_turn",
                               "state IN ('pending', 'answered', 'failed', 'waiting')")
    op.add_column("pipeline_authoring_session", sa.Column(
        "mode", sa.String(16), nullable=False, server_default="review_after"))
    op.create_check_constraint(op.f("ck_pipeline_authoring_session_mode"),
                               "pipeline_authoring_session",
                               "mode IN ('review_after', 'ask_first')")


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
