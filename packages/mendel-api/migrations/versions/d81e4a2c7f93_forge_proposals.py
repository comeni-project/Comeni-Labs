"""The forge as proposals (forge plan, slice 2a): `forge_proposal` and its modules, items,
revisions and events, beside the adaptation tables until the cut-over converts them. No backward
compatibility before v0.1.0: downgrade refuses; restore a verified backup."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d81e4a2c7f93"
down_revision = "c6f2a9e1d847"
branch_labels = None
depends_on = None

STATES = ("drafting", "reviewing", "in_review", "merged", "closed")
KINDS = ("opened", "drafted", "assembled", "assembly_failed", "tested", "published",
         "unpublished", "merged", "rebased", "closed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table('forge_proposal',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('tool', sa.String(length=255), nullable=False),
    sa.Column('reason', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('state', sa.String(16), nullable=False),
    sa.CheckConstraint(_in("state", STATES), name=op.f("ck_forge_proposal_state")),
    sa.Column('assembly', sa.String(length=80), nullable=True),
    sa.Column('tests', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('failure', sa.Text(), nullable=True),
    sa.Column('pull_request', sa.Integer(), nullable=True),
    sa.Column('depends_on', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('opened_by', sa.String(length=128), nullable=False),
    sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('row_version', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_forge_proposal_state'), 'forge_proposal', ['state'], unique=False)
    op.create_index(op.f('ix_forge_proposal_tool'), 'forge_proposal', ['tool'], unique=False)
    op.create_table('forge_proposal_event',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('proposal', sa.String(length=32), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('kind', sa.String(16), nullable=False),
    sa.CheckConstraint(_in("kind", KINDS), name=op.f("ck_forge_proposal_event_kind")),
    sa.Column('data', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('by', sa.String(length=128), nullable=True),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['proposal'], ['forge_proposal.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_forge_proposal_event_order', 'forge_proposal_event', ['proposal', 'seq'], unique=True)
    op.create_index(op.f('ix_forge_proposal_event_proposal'), 'forge_proposal_event', ['proposal'], unique=False)
    op.create_table('forge_proposal_item',
    sa.Column('proposal', sa.String(length=32), nullable=False),
    sa.Column('module', sa.String(length=255), nullable=False),
    sa.Column('item', sa.String(length=255), nullable=False),
    sa.Column('piece', sa.String(length=16), nullable=False),
    sa.Column('status', sa.String(length=16), nullable=False),
    sa.Column('current_n', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['proposal'], ['forge_proposal.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('proposal', 'module', 'item')
    )
    op.create_table('forge_proposal_module',
    sa.Column('proposal', sa.String(length=32), nullable=False),
    sa.Column('module', sa.String(length=255), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['proposal'], ['forge_proposal.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('proposal', 'module')
    )
    op.create_table('forge_proposal_revision',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('proposal', sa.String(length=32), nullable=False),
    sa.Column('module', sa.String(length=255), nullable=False),
    sa.Column('item', sa.String(length=255), nullable=False),
    sa.Column('n', sa.Integer(), nullable=False),
    sa.Column('piece', sa.String(length=16), nullable=False),
    sa.Column('move', sa.String(length=24), nullable=False),
    sa.Column('actor', sa.String(length=16), nullable=False),
    sa.Column('value', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=True),
    sa.Column('because', sa.Text(), nullable=True),
    sa.Column('invocation', sa.String(length=32), nullable=True),
    sa.Column('by', sa.String(length=128), nullable=True),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['proposal'], ['forge_proposal.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_forge_proposal_revision_once', 'forge_proposal_revision', ['proposal', 'module', 'item', 'n'], unique=True)
    op.create_index(op.f('ix_forge_proposal_revision_proposal'), 'forge_proposal_revision', ['proposal'], unique=False)


def downgrade() -> None:
    raise RuntimeError("no backward compatibility before v0.1.0: restore a verified backup")
