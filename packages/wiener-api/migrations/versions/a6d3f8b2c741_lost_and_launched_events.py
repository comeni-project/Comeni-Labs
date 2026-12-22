"""a lost or launching run is an event of Wiener's own

Revision ID: a6d3f8b2c741
Revises: e4b7a2c9f016
Create Date: 2026-12-22 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op

revision: str = 'a6d3f8b2c741'
down_revision: Union[str, Sequence[str], None] = 'e4b7a2c9f016'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BEFORE = ["started", "process_submitted", "process_started", "process_completed", "completed",
          "error", "heartbeat", "cancelled", "measured"]
AFTER = [*BEFORE, "lost", "launched"]


def _in(values: list[str]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _kinds(values: list[str]) -> None:
    op.drop_constraint(op.f("ck_run_event_kind"), "run_event", type_="check")
    op.create_check_constraint(op.f("ck_run_event_kind"), "run_event", f"kind IN ({_in(values)})")


def upgrade() -> None:
    """Audit 4, X6: the worker giving up on a quiet run, and the launcher taking a queued one,
    are recorded as events, so the report and telemetry, which replay events, say what the board
    says. Only the allowed kinds widen; no row changes. Spelled out, not imported."""
    _kinds(AFTER)


def downgrade() -> None:
    # A run that was lost or launching keeps its stored phase and `last_seq`; the deleted events
    # leave gaps in its sequence, which nothing reads as an error. Only 0.0.4 cannot read them.
    op.execute("DELETE FROM run_event WHERE kind IN ('lost', 'launched')")
    _kinds(BEFORE)
