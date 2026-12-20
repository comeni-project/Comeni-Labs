"""Apply data choices to saved measurements, reading only files whose pairing changes."""

from comeni_core.data.dataset import Sample
from fastapi import HTTPException

from mendel_api.db import session_scope
from mendel_api.models import AnalysisData
from mendel_api.services import decisions, inspect, registry
from mendel_api.services.data import grouping, rule, stored
from mendel_api.services.data.files import reader
from mendel_api.services.data.rule import Fix
from mendel_api.settings import settings


def _measured(planned: grouping.Planned) -> Sample | None:
    """A newly paired or split sample, measured now; `None` for files nothing reads. No directory
    is listed and no other sample is read; each path is checked again before it is opened."""
    readers = [reader(f, settings.data_roots) for f in planned.files]
    files = [r.record() for r in readers]
    found = inspect.inspect_sample([(r.name, r.head(inspect.HEAD_BYTES)) for r in readers],
                                   registry.stack(), None, sizes=tuple(f.size for f in files))
    if found.type_id is None:
        return None
    return Sample(name=planned.name, key="unkeyed", files=files, outcome=found.outcome,
                  type_id=found.type_id, facts=grouping.facts(found))


def _regroup(row: AnalysisData) -> None:
    """Pair the saved files again; a sample whose files stay together keeps what it measured."""
    before = {s.identity: s for s in stored.samples(row.samples)}
    listed = stored.files(row)
    unreadable = {f.file.at for f in listed if not f.recognised}
    folders: dict[str, list] = {}
    for found in listed:
        if not found.used_as:
            folders.setdefault(found.file.folder, []).append(found.file)
    grouped = grouping.group([sorted(files, key=lambda f: f.name) for files in folders.values()],
                             stored.reading(row), stored.fixes(row.fixes))
    samples, unfit = [], [f.name for f in grouped.unfit]
    for planned in grouped.samples:
        identity = stored.identity_of(planned.files)
        if identity in before:
            samples.append(before[identity].model_copy(update={"name": planned.name}))
        elif len(planned.files) == 1 and planned.files[0].at in unreadable:
            unfit.append(planned.files[0].name)
        elif (made := _measured(planned)) is not None:
            samples.append(made)
        else:
            unfit += [f.name for f in planned.files]
    stored.put_samples(row, samples)
    holds = {(f.at, f.name): s for s in samples for f in s.files}
    stored.put_files(row, [
        f if f.used_as else f.model_copy(update={
            "sample": (s := holds.get((f.file.at, f.file.name))) and str(s.identity),
            "recognised": s and s.type_id}) for f in listed])
    row.unfit = unfit
    row.scan = {**row.scan, "examples": grouped.examples}


def change(draft_id: str, *, fix: Fix | None = None, undo: int | None = None) -> AnalysisData:
    """Serialize edits; identical retries are no-ops, and active scans cannot overwrite edits."""
    with session_scope() as db:
        row = db.get(AnalysisData, draft_id, with_for_update=True)
        if row is None:
            raise HTTPException(404, f"no data for {draft_id}")
        fixes = stored.fixes(row.fixes)
        if fix is not None and any(
            (f.kind, f.sample, f.file, f.measurement)
            == (fix.kind, fix.sample, fix.file, fix.measurement)
            for f in fixes
        ):
            return row
        if (row.scan or {}).get("state") == "scanning":
            raise HTTPException(
                409, "Wait for the current file read to finish before changing samples."
            )
        if fix is not None:
            samples = stored.samples(row.samples)
            rule.validate(fix, samples, list(row.unfit or []))
            changed = fix.model_copy(update={
                "name": next(s.name for s in samples if s.identity == fix.sample)})
            fixes.append(changed)
        else:
            if undo is None or not 0 <= undo < len(fixes):
                raise HTTPException(404, f"no fix {undo}")
            changed = fixes[undo]
            # Old versions could append an identical choice repeatedly. Undo that logical
            # choice once, including those retries, while preserving other changes.
            fixes = [f for f in fixes if f != changed]
        stored.put_fixes(row, fixes)
        if changed.kind == "use_file":
            _regroup(row)
        row.revision = (row.revision or 0) + 1
        db.flush()
    decisions.data_changed(draft_id)
    return row
