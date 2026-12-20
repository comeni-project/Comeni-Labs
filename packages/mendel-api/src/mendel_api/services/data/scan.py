"""Scanning an analysis's ticked folders (#511): every file listed, paired into samples, and each
sample measured from its files' heads where they lie.

**A sample measured once.** A rescan reuses what a sample measured when it is the same files,
each with the same size, modification time and inode, under the same registry and measurer
versions (#570); anything else is measured again. A rewrite that keeps all three stats is not
seen, which the operator accepted on 2026-11-18 over hashing every head.

**At most `inspect.AT_ONCE` samples' heads at a time** (#571): two samples are measured at
once, each sample's heads read, measured and dropped before that worker takes the next, and
only the facts are kept. Never every head first. Nothing is copied.

**It never raises.** A job that raised would leave the page saying *scanning* for ever; a failure
is written down as `failed`, with what went wrong, and the person can tick again.
"""

import hashlib
import importlib.metadata
import json
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

from comeni_core.data.dataset import DataFile, Sample

from mendel_api.db import session_scope
from mendel_api.models import AnalysisData
from mendel_api.services import decisions, inspect, registry
from mendel_api.services.data import grouping, stored
from mendel_api.services.data.files import FileReader, LocalFile, cloud, is_cloud, reader
from mendel_api.services.data.roots import inside_roots
from mendel_api.services.data.rule import Fix, Rule
from mendel_api.services.data.types import ListedFile, Scan
from mendel_api.settings import settings


def _files(folders: list[str]) -> list[list[FileReader]]:
    """Each ticked folder's own regular files (not its subfolders', which are ticked on their
    own), sorted by name; hidden ones left out. A local folder's files are resolved, each inside
    a data root, and **a link that leads outside the roots is skipped, not followed**
    (Checkpoint A). A cloud folder is listed by Wiener, which holds its source's keys (#516). A
    folder ticked twice counts once."""
    roots = settings.data_roots
    seen: set[str] = set()
    out = []
    for folder in folders:
        if is_cloud(folder):
            if folder in seen:
                continue
            seen.add(folder)
            out.append(sorted(cloud().files(folder), key=lambda f: f.name))
            continue
        where = inside_roots(folder, roots)
        if str(where) in seen:
            continue
        seen.add(str(where))
        kept: dict[Path, LocalFile] = {}
        with os.scandir(where) as entries:
            # A file before any link to it, so a file linked beside itself keeps its own name.
            for entry in sorted(entries, key=lambda e: (e.is_symlink(), e.name)):
                if entry.name.startswith("."):
                    continue
                try:
                    resolved = inside_roots(entry.path, roots)
                except ValueError:
                    continue
                if resolved.is_file():
                    # **Under the name it was found by**: a folder of links named for patients is
                    # read as those patients, not as the files they lead to (audit 2, D5).
                    kept.setdefault(resolved, LocalFile(resolved, entry.name, str(where)))
        out.append(sorted(kept.values(), key=lambda f: f.name))
    return out


class _Stale(Exception):
    """The draft is gone, or the person ticked again: this scan's results are nobody's."""


class _Before(NamedTuple):
    """What this scan starts from."""

    rule: Rule
    fixes: list[Fix]
    references: set[str]
    measured: dict[str, Sample]
    """Samples by the key their facts were measured under."""
    scan: Scan


def _save(draft_id: str, revision: int, change: Callable[[AnalysisData], None]) -> None:
    """Write what this scan found, **only while it is still the newest scan of a live draft**."""
    with session_scope() as db:
        row = db.get(AnalysisData, draft_id, with_for_update=True)
        if row is None or row.revision != revision:
            raise _Stale()
        change(row)


def _said(draft_id: str, revision: int, scan: Scan) -> None:
    _save(draft_id, revision, lambda row: setattr(row, "scan", scan.model_dump()))


def _measurers() -> str:
    """What measures a sample besides the registry: the inspection code's released versions."""
    return ",".join(importlib.metadata.version(name) for name in ("comeni-inspect", "mendel-api"))


def _key(digest: str, chosen: list[FileReader]) -> str:
    """The reuse key of one sample (#570): its files in order, each identified by what changes
    with its bytes (a local file's size, modification time and inode; a cloud object's size and
    ETag), the registry digest and the measurers' versions. A digest of them, so the stored key
    says nothing about the files. A local file's part is what it always was, so nothing is
    measured again for this change."""
    made = [digest, _measurers(), [f.key_part() for f in chosen]]
    return "sha256:" + hashlib.sha256(json.dumps(made).encode()).hexdigest()


def scan(draft_id: str, *, who: str, revision: int | None = None) -> None:
    """Read the ticked folders of `draft_id` again. A sample whose files are unchanged keeps
    what it measured (#570); every other is measured from its files' heads. `revision` is the
    tick this scan answers; a newer tick makes it stale and it stops writing."""
    try:
        with session_scope() as db:
            row = db.get(AnalysisData, draft_id)
            if row is None:
                return
            folders = list(row.folders or [])
            revision = row.revision if revision is None else revision
            before = _Before(
                stored.reading(row), stored.fixes(row.fixes),
                {r.file.at for r in stored.references(row.references)},
                {s.measured_under: s for s in stored.samples(row.samples) if s.measured_under},
                stored.scan(row))
        _run(draft_id, folders, revision, before)
        _measure_pending_references(draft_id, revision)
    except _Stale:
        return


def _measure_pending_references(draft_id: str, revision: int) -> None:
    """Measure each reference recorded unmeasured (a cloud object added by hand, #653), here in
    the worker, where Wiener may be asked. One that cannot be read stays unmeasured."""
    from mendel_api.services.data.references import measured_facts

    with session_scope() as db:
        row = db.get(AnalysisData, draft_id)
        found = stored.references(row.references) if row is not None else []
    if all(r.measured for r in found):
        return
    updated = []
    for ref in found:
        if not ref.measured:
            try:
                opened = reader(ref.file, settings.data_roots)
                ref = ref.model_copy(update={"measured": True, "file": opened.record(),
                                             "facts": measured_facts(opened)})
            except (ValueError, OSError):
                pass  # gone or unreadable now: left for the next scan to try
        updated.append(ref)
    _save(draft_id, revision, lambda row: stored.put_references(row, updated))
    decisions.data_changed(draft_id)


# Folders whose files are the study's references, not samples (walk 2026-11-16). Only names
# that say *reference*: `genomes/` is where a lab keeps its isolates' assemblies (Checkpoint D).
REFERENCE_FOLDERS = frozenset({"reference", "references", "ref", "refs"})


def _is_reference(file: FileReader, references: set[str]) -> bool:
    """A file named as a reference is the study's, not a sample (#511)."""
    return str(file) in references or file.folder_name.lower() in REFERENCE_FOLDERS


def _run(draft_id: str, folders: list[str], revision: int, before: _Before) -> None:
    try:
        groups = _files(folders)
        total = sum(len(g) for g in groups)
        going = before.scan.model_copy(update={"state": "scanning", "total": total, "done": 0,
                                               "error": None})
        _said(draft_id, revision, going)
        stack, digest = registry.stack(), registry.digest()
        files: list[ListedFile] = []
        opened: dict[tuple[str, str], FileReader] = {}
        folders_of: list[list[DataFile]] = []
        for listed in groups:
            mine = []
            for file in listed:
                try:
                    record = file.record()
                except OSError:
                    continue  # gone since it was listed: not a file of this folder any more
                if _is_reference(file, before.references):
                    files.append(ListedFile(file=record, used_as=(
                        "reference" if record.at in before.references else "candidate")))
                    continue
                opened[record.at, record.name] = file
                mine.append(record)
            folders_of.append(mine)
        grouped = grouping.group(folders_of, before.rule, before.fixes)
        unfit = [f.name for f in grouped.unfit]
        files += [ListedFile(file=f) for f in grouped.unfit]
        done = len(files)
        # Planned in order, then measured two at a time (#571): `inspect.AT_ONCE` children may run
        # at once, and samples went one after another. Results are taken in the order planned,
        # never in the order they finish, so the output is the same.
        plan = []
        for planned in grouped.samples:
            readers = [opened[f.at, f.name] for f in planned.files]
            key = _key(digest, readers)
            plan.append((planned, readers, key, before.measured.get(key)))

        def measure(entry):
            planned, readers, _, _ = entry
            try:
                heads = [(r.name, r.head(inspect.HEAD_BYTES)) for r in readers]
            except OSError:
                return None  # gone, or not a regular file any more: not a sample
            return inspect.inspect_sample(heads, stack, None,
                                          sizes=tuple(f.size for f in planned.files))

        samples: list[Sample] = []
        said_at = time.monotonic()
        pool = ThreadPoolExecutor(max_workers=inspect.AT_ONCE)
        try:
            results = pool.map(measure, [e for e in plan if e[3] is None])
            for planned, _, key, kept in plan:
                done += len(planned.files)
                if kept is not None:
                    # Unchanged since it was measured: its facts are still what it measures.
                    sample = kept.model_copy(update={"name": planned.name,
                                                     "files": planned.files})
                else:
                    found = next(results)
                    if found is None:
                        continue
                    if found.type_id is None:
                        # Nothing reads it: listed with the other unread files, not a sample.
                        unfit += [f.name for f in planned.files]
                        files += [ListedFile(file=f) for f in planned.files]
                        continue
                    sample = Sample(name=planned.name, key="unkeyed", files=planned.files,
                                    outcome=found.outcome, type_id=found.type_id,
                                    measured_under=key, facts=grouping.facts(found))
                samples.append(sample)
                files += [ListedFile(file=f, sample=sample.identity, recognised=sample.type_id)
                          for f in planned.files]
                # At most twice a second (#573): a transaction per sample was most of a reused
                # scan's time, and the page polls every 2 s.
                if kept is None and time.monotonic() - said_at >= 0.5:
                    said_at = time.monotonic()
                    _said(draft_id, revision, going.model_copy(update={"done": done}))
        finally:
            # A stale or failed scan starts no more children than are already running.
            pool.shutdown(wait=True, cancel_futures=True)

        def keep(row: AnalysisData) -> None:
            stored.put_files(row, files)
            stored.put_samples(row, samples)
            row.unfit = unfit
        _save(draft_id, revision, keep)
        decisions.data_changed(draft_id)
        _said(draft_id, revision, Scan(
            state="done", done=done, total=total, examples=grouped.examples, read=folders,
            finished_at=datetime.now(UTC).isoformat()))
    except _Stale:
        raise
    except Exception as failed:  # noqa: BLE001 — a scan says what went wrong, never hangs
        # **What was last read well stays** (audit 2, D10), with when that was and of which
        # folders: one folder that cannot be read is no reason to lose every sample. A run is not
        # sent while the folders are not the ones read (`bindings`).
        _said(draft_id, revision, before.scan.model_copy(update={
            "state": "failed", "error": str(failed)[:500]}))


def finished(draft_id: str, revision: int) -> bool:
    """Whether the scan for `revision` is the newest and finished well."""
    with session_scope() as db:
        row = db.get(AnalysisData, draft_id)
        return bool(row and row.revision == revision and (row.scan or {}).get("state") == "done")


def sweep_interrupted() -> int:
    """Scans a worker lost (restarted, or timed out) say so, rather than reading for ever. Run when
    the worker starts: no scan of its own is running yet. Returns how many."""
    with session_scope() as db:
        rows = [r for r in db.query(AnalysisData).all()
                if (r.scan or {}).get("state") == "scanning"]
        for row in rows:
            row.scan = stored.scan(row).model_copy(update={
                "state": "failed",
                "error": "the scan was interrupted; press Read again"}).model_dump()
        return len(rows)
