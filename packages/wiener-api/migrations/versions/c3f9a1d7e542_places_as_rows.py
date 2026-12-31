"""places to run as rows, and every run held to one

Revision ID: c3f9a1d7e542
Revises: b8e2d4f61a09
Create Date: 2026-12-31 00:00:00.000000

"""
import json
import re
from datetime import UTC, datetime
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c3f9a1d7e542'
down_revision: Union[str, Sequence[str], None] = 'b8e2d4f61a09'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RUNNERS, AT_ONCE_HERE, HERE = "running.runners", "running.at_once_here", "local"
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def _value(raw):
    return json.loads(raw) if isinstance(raw, str) else raw


def upgrade() -> None:
    """Keys and one source, decision 2. Each lab's places move from the `running.runners` setting
    into rows, as the code read them: a record with no good name, a second record of one name, or
    one named `local` is left out, as it was never built. Every lab gets its `local` row, with this
    computer's runs at once moved into it. A place a run names that is no longer set up gets a
    removed row, its kind from the run, so the foreign key holds. `runner_check` keeps no foreign
    key: it holds the checks of cloud data sources too, keyed `source:<name>`. Sealed keys move as they
    are: no settings key is needed. Spelled out, not imported."""
    op.create_table(
        "runner",
        sa.Column("lab_id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(40), primary_key=True),
        sa.Column("record", sa.JSON().with_variant(sa.dialects.postgresql.JSONB(), "postgresql"),
                  nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.String(200), nullable=False),
    )
    bind = op.get_bind()
    now = datetime.now(UTC)
    rows: dict[tuple[str, str], dict] = {}
    settings = bind.execute(sa.text(
        "SELECT lab_id, key, value FROM wiener_setting WHERE key IN (:r, :a)"),
        {"r": RUNNERS, "a": AT_ONCE_HERE}).all()
    labs = {lab for (lab,) in bind.execute(sa.text(
        "SELECT lab_id FROM run UNION SELECT lab_id FROM wiener_setting"))}
    for lab in labs:
        rows[(lab, HERE)] = {"record": {"name": HERE, "kind": HERE}, "removed": None}
    for lab, key, raw in settings:
        value = _value(raw)
        if key == AT_ONCE_HERE and str(value).isdigit():
            rows.setdefault((lab, HERE), {"record": {"name": HERE, "kind": HERE}, "removed": None})
            rows[(lab, HERE)]["record"]["at_once"] = int(value)
        if key == RUNNERS:
            for record in value if isinstance(value, list) else []:
                name = record.get("name") if isinstance(record, dict) else None
                if not isinstance(name, str) or not NAME.match(name) or name == HERE \
                        or (lab, name) in rows:
                    continue
                rows[(lab, name)] = {"record": record, "removed": None}
    named = bind.execute(sa.text("SELECT DISTINCT lab_id, runner, executor FROM run")).all()
    for lab, name, kind in named:
        if (lab, name) not in rows:
            rows[(lab, name)] = {"record": {"name": name, "kind": kind or "unknown", "label": name},
                                 "removed": now}
    table = sa.table("runner", sa.column("lab_id"), sa.column("name"), sa.column("record", sa.JSON),
                     sa.column("removed_at"), sa.column("updated_at"), sa.column("updated_by"))
    if rows:
        op.bulk_insert(table, [
            {"lab_id": lab, "name": name, "record": row["record"], "removed_at": row["removed"],
             "updated_at": now, "updated_by": "migration"}
            for (lab, name), row in sorted(rows.items())])
    op.execute(sa.text("DELETE FROM wiener_setting WHERE key IN (:r, :a)").bindparams(
        r=RUNNERS, a=AT_ONCE_HERE))
    op.create_foreign_key("fk_run_runner", "run", "runner", ["lab_id", "runner"],
                          ["lab_id", "name"], ondelete="RESTRICT")


def downgrade() -> None:
    """The live places go back into the setting, with this computer's runs at once."""
    bind = op.get_bind()
    op.drop_constraint("fk_run_runner", "run", type_="foreignkey")
    places = bind.execute(sa.text(
        "SELECT lab_id, name, record FROM runner WHERE removed_at IS NULL ORDER BY name")).all()
    by_lab: dict[str, list] = {}
    now = datetime.now(UTC)
    for lab, name, raw in places:
        record = _value(raw)
        if name == HERE:
            if record.get("at_once"):
                bind.execute(sa.text(
                    "INSERT INTO wiener_setting (lab_id, key, value, updated_at, updated_by) "
                    "VALUES (:l, :k, :v, :t, 'migration')"),
                    {"l": lab, "k": AT_ONCE_HERE, "v": json.dumps(str(record["at_once"])), "t": now})
            continue
        by_lab.setdefault(lab, []).append(record)
    for lab, records in by_lab.items():
        bind.execute(sa.text(
            "INSERT INTO wiener_setting (lab_id, key, value, updated_at, updated_by) "
            "VALUES (:l, :k, :v, :t, 'migration')"),
            {"l": lab, "k": RUNNERS, "v": json.dumps(records), "t": now})
    op.drop_table("runner")
