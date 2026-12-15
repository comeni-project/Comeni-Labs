"""The builder agent's conversation summaries are recorded with purpose `compaction` (step 2,
slice 4 of the agent rework)."""

from alembic import op

revision = "f49a7f69fc75"
down_revision = "c5dc49877cf5"
branch_labels = None
depends_on = None

FORGE = "'analysis', 'implementation', 'repair', 'chat', 'review'"
BEFORE = "'goal', 'family', 'chat', 'tier4', 'agent'"
AFTER = "'gap', 'ask', 'readback', 'characterise_family', 'characterise'"
"""The builder's purposes either side of `compaction`, in `Purpose`'s order."""


def _purposes(builder: str) -> None:
    op.drop_constraint(op.f("ck_ai_invocation_agent_purpose"), "ai_invocation", type_="check")
    op.create_check_constraint(op.f("ck_ai_invocation_agent_purpose"), "ai_invocation",
        f"(agent = 'forge' AND purpose IN ({FORGE})) OR "
        f"(agent = 'builder' AND purpose IN ({builder}))")


def upgrade():
    _purposes(f"{BEFORE}, 'compaction', {AFTER}")


def downgrade():
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
