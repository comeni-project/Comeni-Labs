"""The engine's build belongs to the draft, and is what is saved (audit 1, 2026-12-19).

It was kept on the conversation and read by the canvas, while saving and running read the drawing.
Each is moved as it is. What was saved before is not marked as saved from a build, because it was
not: such a pipeline shows as changed since it was saved, and saving it again writes the build. No
backward compatibility before v0.1.0: downgrade refuses.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a7c4e9d21b58"
down_revision = "b3d9f1e7a250"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("pipeline_draft", sa.Column(
        "build", postgresql.JSONB(), nullable=False, server_default="{}"))
    op.add_column("pipeline_draft", sa.Column("build_identity", sa.String(80), nullable=True))
    op.add_column("pipeline_draft", sa.Column("kept_build", sa.String(80), nullable=True))
    op.add_column("pipeline_draft", sa.Column("kept_runs", sa.String(80), nullable=True))
    op.execute("""
        UPDATE pipeline_draft d SET build = s.blueprint::jsonb
        FROM pipeline_authoring_session s
        WHERE s.draft_id = d.id AND s.blueprint::jsonb <> '{}'::jsonb""")
    # What was saved came from the drawing, which had not changed: compared with it, a file saved
    # wrong would still read as up to date, and Run would go on using it.
    op.execute("UPDATE pipeline_draft SET kept_graph = NULL WHERE build <> '{}'::jsonb")
    op.drop_column("pipeline_authoring_session", "blueprint")
    op.drop_column("pipeline_authoring_session", "registry_digest")


def downgrade() -> None:
    raise NotImplementedError("no backward compatibility before v0.1.0")
