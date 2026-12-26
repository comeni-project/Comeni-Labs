"""Samples, and what was said of them, are kept by their files (audit 2 and 3, 2026-12-20).

Labels and choices were kept by a sample's name, which repeats and moves. Each goes to the sample
that has the name now. A label whose name no sample has is dropped: whose it was cannot be known.
Files have no stamp until the data is read again, so they are not compared until then.

Revision ID: c5e8d2a71f94
Revises: a7c4e9d21b58
"""

import posixpath

import sqlalchemy as sa
from alembic import context, op
from comeni_core.data.dataset import DataFile, Reference, Sample
from comeni_core.data.key import keys
from sqlalchemy.dialects.postgresql import JSONB

revision = "c5e8d2a71f94"
down_revision = "a7c4e9d21b58"
branch_labels = None
depends_on = None

DATA = sa.table("analysis_data", sa.column("draft_id", sa.String), *(
    sa.column(name, JSONB) for name in ("files", "samples", "references", "fixes", "columns")))


def _file(path: str, size: int = 0) -> DataFile:
    return DataFile(at=path, name=posixpath.basename(path), folder=posixpath.dirname(path),
                    size=size)


def moved(row: dict) -> dict:
    """One analysis's data in the new form."""
    sizes = {f["path"]: f.get("size", 0) for f in row["files"] or []}
    old = [s for s in row["samples"] or [] if s.get("files")]
    samples = [Sample(
        name=s["name"], key=key, files=[_file(p, sizes.get(p, 0)) for p in s["files"]],
        outcome=s.get("outcome") or "", type_id=s.get("type_id"), facts=s.get("facts") or [],
        left_out=bool(s.get("left_out")), measured_under=s.get("key"))
        for s, key in zip(old, keys([s["name"] for s in old]), strict=True)]
    who = {s.name: str(s.identity) for s in samples}
    # A pairing starts from a sample that is gone once it is applied: its file, alone, is read 1.
    halves = {str(Sample(files=[f], name="x", key="x").identity): f
              for s in samples for f in s.files}
    fixes = []
    for fix in row["fixes"] or []:
        name, identity = fix["sample"], who.get(fix["sample"])
        if fix["kind"] == "use_file":
            first = next((i for i, f in halves.items()
                          if f.name != fix.get("file") and f.name.split(".", 1)[0] == name), None)
            identity = first or identity
        if identity is not None:
            fixes.append({**fix, "sample": identity, "name": name})
    return {
        "samples": [s.model_dump(mode="json") for s in samples],
        "files": [{"file": _file(f["path"], f.get("size", 0)).model_dump(mode="json"),
                   "sample": who.get(f.get("sample") or ""), "recognised": f.get("recognised"),
                   "used_as": f.get("used_as")} for f in row["files"] or []],
        "references": [Reference(
            file=_file(r["path"]), **{k: v for k, v in r.items() if k not in ("path", "name")}
        ).model_dump(mode="json") for r in row["references"] or []],
        "fixes": fixes,
        "columns": {column: {who[name]: value for name, value in values.items() if name in who}
                    for column, values in (row["columns"] or {}).items()},
    }


def upgrade() -> None:
    if context.is_offline_mode():
        return  # no rows to read, and no column changes
    connection = op.get_bind()
    for row in connection.execute(sa.select(DATA)).mappings().all():
        connection.execute(DATA.update().where(DATA.c.draft_id == row["draft_id"])
                           .values(**moved(dict(row))))


def downgrade() -> None:
    raise NotImplementedError("no backward compatibility before v0.1.0")
