"""An analysis's data (#511): the folder tree under the data roots, the folders an analysis
ticks, and what was found in them. An analysis is a draft, so its data is addressed by the
draft's id."""

import logging
from typing import Literal

from comeni_core.diagnostics import coded
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from mendel_api import identity, jobs
from mendel_api.db import session_scope
from mendel_api.models import AnalysisData, PipelineDraft
from mendel_api.refusals import REFUSES
from mendel_api.services.data import roots, rule, sheet, standard
from mendel_api.services.data.bindings import Bindings, bind
from mendel_api.services.data.kinds import Reader
from mendel_api.services.data.rule import Fix, Rule
from mendel_api.services.data.summary import summary
from mendel_api.services.data.types import (
    AnalysisDataView,
    DataSample,
    FilesPage,
    Reference,
    RuleResult,
    Scan,
    ScannedFile,
)
from mendel_api.settings import settings

router = APIRouter(prefix="/data", tags=["data"])
log = logging.getLogger(__name__)


class Folders(BaseModel):
    folders: list[str]


@router.get("/tree", operation_id="readDataTree", summary="A folder under the data roots",
            responses=REFUSES)
def read_tree(path: str | None = None,
              file_offset: int = Query(default=0, ge=0)) -> roots.FolderListing:
    """The folder's subfolders and file count, each saying what it looks like; no `path` lists
    the roots themselves."""
    from pathlib import Path

    from mendel_api.services.data import kinds

    listing = roots.list_folder(path, settings.person_roots, offset=file_offset)
    for folder in listing.folders:
        folder.looks_like = kinds.looks_like(Path(folder.path))
    if listing.entries:
        tables = kinds._tables()
        reference = Path(listing.path).name.lower() in kinds.REFERENCE_FOLDERS
        for entry in listing.entries:
            entry.type_id = kinds.kind_of(entry.name, reference_folder=reference, tables=tables)
    return listing


@router.get("/readers", operation_id="readDataReaders",
            summary="The kinds of data Comeni reads, from which files, and what it measures",
            responses=REFUSES)
def read_readers() -> list[Reader]:
    from mendel_api.services.data import kinds

    return kinds.readers()


class Machine(BaseModel):
    cpus: int
    load: float
    """Processes waiting or running, over the last minute."""
    memory_gb: float
    memory_free_gb: float
    disk_free_gb: float
    """Free space where the data is, or where this server runs when no data folder is set."""


@router.get("/machine", operation_id="readMachine", summary="This machine: CPUs, memory, disk",
            responses=REFUSES)
def machine() -> Machine:
    import os
    import shutil

    def meminfo(key: str) -> float:
        try:
            with open("/proc/meminfo") as handle:
                for line in handle:
                    if line.startswith(key + ":"):
                        return int(line.split()[1]) / 2**20
        except OSError:
            pass
        return 0.0

    where = settings.person_roots[0] if settings.person_roots else "."
    try:
        free = shutil.disk_usage(where).free / 2**30
    except OSError:
        free = 0.0
    return Machine(cpus=os.cpu_count() or 1, load=round(os.getloadavg()[0], 1),
                   memory_gb=round(meminfo("MemTotal"), 1),
                   memory_free_gb=round(meminfo("MemAvailable"), 1), disk_free_gb=round(free, 1))


@router.get("/reference-types", operation_id="readReferenceTypes",
            summary="The kinds of file a reference can be", responses=REFUSES)
def reference_types() -> list[str]:
    """Every declared type that is one file for the whole study (a genome, an annotation, an
    index), which is what a reference is."""
    from mendel_api.services import registry

    return sorted(t for t, grain in registry.stack().vocabulary.grains.items()
                  if str(grain) == "study")


def _file_totals(row: AnalysisData) -> tuple[int, int]:
    """How many files are listed and their total size, **counted in the database** (#592): the
    list is thousands of rows for a large analysis, and the view is polled every 2 s while a
    scan runs."""
    from sqlalchemy import text
    from sqlalchemy.orm import object_session

    def counted(db) -> tuple[int, int]:
        if db.get_bind().dialect.name == "postgresql":
            count, size = db.execute(text(
                "SELECT jsonb_array_length(files), COALESCE((SELECT SUM((f->>'size')::bigint) "
                "FROM jsonb_array_elements(files) f), 0) FROM analysis_data "
                "WHERE draft_id = :d"), {"d": row.draft_id}).one_or_none() or (0, 0)
            return int(count or 0), int(size or 0)
        files = list(db.get(AnalysisData, row.draft_id).files or [])
        return len(files), sum(f.get("size", 0) for f in files)

    # A row handed over after its session closed (`edits.change`) is counted in a new one.
    if (db := object_session(row)) is not None:
        return counted(db)
    with session_scope() as db:
        return counted(db)


def _view(draft_id: str, row: AnalysisData | None) -> AnalysisDataView:
    if row is None:
        return AnalysisDataView(draft_id=draft_id)
    samples = list(row.samples or [])
    scanned = Scan(**(row.scan or {}))
    listed, size = _file_totals(row)
    return AnalysisDataView(
        draft_id=draft_id, folders=list(row.folders or []), scan=scanned,
        samples=[DataSample(**s) for s in samples], files=listed,
        revision=row.revision, rule=Rule(**row.rule) if row.rule else Rule(),
        fixes=[Fix(**f) for f in row.fixes or []],
        rule_result=RuleResult(samples=len(samples), unfit=len(row.unfit or []),
                               examples=scanned.examples),
        checks=rule.checks(samples, list(row.unfit or []), [Fix(**f) for f in row.fixes or []]),
        references=[Reference(**r) for r in row.references or []],
        columns=dict(row.columns or {}),
        summary=summary(samples, listed, size))


def _draft(db, draft_id: str) -> None:
    if db.get(PipelineDraft, draft_id) is None:
        raise HTTPException(status_code=404, detail=f"no draft {draft_id}")


class Standards(BaseModel):
    """Standard reference sets this registry offers, each with its state on this machine."""

    enabled: bool
    """Whether downloads are switched on here (`registry.reference_downloads`)."""
    available: bool
    """Whether this installation has a reference folder to download into."""
    sets: list[standard.StandardView]


def _downloads_on() -> bool:
    from comeni_core.settings import catalogue

    from mendel_api.services.installation import installation

    return bool(installation().get(catalogue.REFERENCE_DOWNLOADS))


def _standard_sets():
    """The registry's sets: the one seam the route tests replace."""
    from mendel_api.services import registry

    return registry.stack().vocabulary.standards


def _standard_set(set_id: str):
    found = next((s for s in _standard_sets() if s.set == set_id), None)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no standard reference set {set_id}")
    return found


@router.get("/standards", operation_id="readStandardReferences",
            summary="Standard reference sets, and which are on this machine")
def read_standards() -> Standards:
    """**Read from disk at every call** (`services/data/standard.py`): a set's folder is its
    state, so one deleted by hand reads as absent."""
    root = settings.reference_root
    return Standards(enabled=_downloads_on(), available=root is not None,
                     sets=[standard.view(root, s) for s in _standard_sets()])


@router.post("/standards/{set_id}/download", operation_id="downloadStandardReference",
             summary="Download and verify a standard reference set, once for this machine",
             responses=REFUSES)
async def download_standard(set_id: str) -> standard.StandardView:
    """Queued on Mendel's worker, the one service that may write the reference folder. **Off
    unless switched on** (`MI0230`): switched off, nothing reaches the internet."""
    found = _standard_set(set_id)
    if not _downloads_on() or settings.reference_root is None:
        raise HTTPException(status_code=409, detail=coded(
            "MI0230", "standard reference downloads are switched off on this installation"))
    shown = standard.view(settings.reference_root, found)
    if shown.status.state in ("ready", "downloading"):
        return shown
    from mendel_api import jobs

    await jobs.enqueue("download_standard_reference", set_id, job_id=f"standard:{set_id}")
    return shown.model_copy(update={"status": standard.StandardState(
        state="downloading", total=found.size)})


@router.post("/{draft_id}/standards/{set_id}", operation_id="useStandardReference",
             summary="Use a downloaded standard reference set in this analysis",
             responses=REFUSES)
async def use_standard(draft_id: str, set_id: str) -> AnalysisDataView:
    """Each file becomes this analysis's reference of its type, replacing any it had, and is
    measured like any reference. Only a set whose every file matched its checksum (`MI0231`)."""
    found = _standard_set(set_id)
    shown = standard.view(settings.reference_root, found)
    if shown.status.state != "ready":
        raise ValueError(coded("MI0231", f"{found.label} is not downloaded and verified yet"))
    made = [await run_in_threadpool(_measured_reference, NamedFile(path=f.path, type_id=f.type_id))
            for f in shown.files if f.path]
    types = {m.type_id for m in made}

    def keep(row):
        kept = [r for r in (row.references or []) if r["type_id"] not in types]
        row.references = [*kept, *(m.model_dump(mode="json") for m in made)]
    return await _rescan(draft_id, keep)


@router.get("/{draft_id}", operation_id="readAnalysisData",
            summary="An analysis's data: its folders, samples and scan", responses=REFUSES)
def read_data(draft_id: str) -> AnalysisDataView:
    with session_scope() as db:
        _draft(db, draft_id)
        return _view(draft_id, db.get(AnalysisData, draft_id))


@router.get("/{draft_id}/files", operation_id="readAnalysisFiles",
            summary="A page of the files in an analysis's folders", responses=REFUSES)
def read_files(draft_id: str, offset: int = 0, limit: int = 200) -> FilesPage:
    with session_scope() as db:
        _draft(db, draft_id)
        row = db.get(AnalysisData, draft_id)
        files = list(row.files or []) if row else []
        references = {r["path"]: r["type_id"] for r in (row.references or [])} if row else {}
        left_out = {s["name"] for s in (row.samples or []) if s.get("left_out")} if row else set()
    limit = max(1, min(limit, 1000))

    def shown(f: dict) -> ScannedFile:
        # What it is used as now, read beside the file (#535): a reference is its kind, and a
        # left-out sample's file is used for nothing.
        return ScannedFile(**{**f, "recognised": f.get("recognised") or references.get(f["path"]),
                              "left_out": bool(f.get("sample")) and f["sample"] in left_out})

    return FilesPage(files=[shown(f) for f in files[max(0, offset):offset + limit]],
                     total=len(files))


def _changed(draft_id: str, change) -> int:
    """Apply `change` to the analysis's data row and move it to a new revision, scanning."""
    with session_scope() as db:
        _draft(db, draft_id)
        row = db.get(AnalysisData, draft_id)
        if row is None:
            row = _blank(draft_id)
            db.add(row)
        change(row)
        row.revision = (row.revision or 0) + 1
        row.scan = Scan(state="scanning").model_dump()
        revision = row.revision
    from mendel_api.services import decisions

    # What the data says may have moved already (a reference is an input at once).
    decisions.data_changed(draft_id)
    return revision


def _not_started(draft_id: str, revision: int) -> None:
    with session_scope() as db:
        row = db.get(AnalysisData, draft_id)
        if row is not None and row.revision == revision:
            said = "the scan could not start; tick the folder again"
            row.scan = Scan(state="failed", error=said).model_dump()


def _current_view(draft_id: str) -> AnalysisDataView:
    with session_scope() as db:
        return _view(draft_id, db.get(AnalysisData, draft_id))


async def _rescan(draft_id: str, change) -> AnalysisDataView:
    """Apply `change` to the analysis's data row, then queue a scan of its newest revision. A scan
    that cannot be queued says so rather than scanning for ever.

    **Async only to await the queue** (#560): the database work runs in the thread pool, as
    the API is one process and a query on the event loop holds every other request."""
    revision = await run_in_threadpool(_changed, draft_id, change)
    try:
        await jobs.enqueue("scan_analysis_data", draft_id, identity.default_author(), revision,
                           job_id=jobs.job_id_for("scan", draft_id, str(revision)))
    except Exception:  # noqa: BLE001 — a scan nobody will run must not say it is scanning
        log.exception("scan %s:%s could not be queued", draft_id, revision)
        await run_in_threadpool(_not_started, draft_id, revision)
    return await run_in_threadpool(_current_view, draft_id)


def _ticked(folder: str) -> str:
    """A local folder checked against the data roots; a cloud folder (#516) as its URI, ending in
    `/`. Mendel's API holds no keys, so a cloud folder is checked when the worker lists it
    through Wiener, which refuses one outside every configured source."""
    if folder.startswith(("s3://", "az://")):
        rest = folder.split("://", 1)[1]
        if not rest or ".." in rest.split("/") or any(c in folder for c in "\\\n\r\t"):
            raise ValueError(coded("MI0221", f"{folder} is not a cloud folder Comeni can read"))
        return folder.rstrip("/") + "/"
    return str(roots.inside_folder(folder, settings.person_roots))


@router.put("/{draft_id}/folders", operation_id="tickDataFolders",
            summary="Tick the folders an analysis reads, and scan them", responses=REFUSES)
async def tick_folders(draft_id: str, body: Folders) -> AnalysisDataView:
    """Each folder is checked against the data roots, then the scan is queued: the page polls
    `readAnalysisData` while it runs."""
    ticked = await run_in_threadpool(lambda: sorted({_ticked(f) for f in body.folders}))
    return await _rescan(draft_id, lambda row: setattr(row, "folders", ticked))


class Pattern(BaseModel):
    pattern: str | None


@router.put("/{draft_id}/rule", operation_id="setReadingRule",
            summary="Read the files into samples by a pattern, and scan again", responses=REFUSES)
async def set_rule(draft_id: str, body: Pattern) -> AnalysisDataView:
    """`{sample}` and `{read}` in a file name; `null` returns to the default pairing. The person's
    rule is theirs and unconfirmed until **Looks right**."""
    chosen = Rule(pattern=body.pattern, origin="you" if body.pattern else "rule")
    if chosen.pattern is not None:
        rule.group([], chosen, [])  # refuses a bad pattern now, with MI0223
    return await _rescan(draft_id, lambda row: setattr(row, "rule", chosen.model_dump()))


@router.post("/{draft_id}/rule/confirm", operation_id="confirmReadingRule",
             summary="The reading rule looks right", responses=REFUSES)
def confirm_rule(draft_id: str) -> AnalysisDataView:
    with session_scope() as db:
        _draft(db, draft_id)
        row = db.get(AnalysisData, draft_id)
        if row is None:
            raise HTTPException(status_code=404, detail=f"no data for {draft_id}")
        row.rule = (Rule(**row.rule) if row.rule else Rule()).model_copy(
            update={"confirmed": True}).model_dump()
        return _view(draft_id, row)


class FixRequest(BaseModel):
    kind: Literal["use_file", "leave_out", "keep"]
    sample: str
    file: str | None = None
    measurement: str | None = None


@router.post("/{draft_id}/fixes", operation_id="applyDataFix",
             summary="Apply a sample choice using saved measurements",
             responses=REFUSES)
def apply_fix(draft_id: str, body: FixRequest,
              background_tasks: BackgroundTasks) -> AnalysisDataView:
    """A fix is kept and applied on every scan, so it survives the next one. **Recorded as the
    person's**: who made a change is the server's to say, never the page's."""
    from mendel_api.services.data import edits

    made = Fix(kind=body.kind, sample=body.sample, file=body.file, measurement=body.measurement)
    view = _view(draft_id, edits.change(draft_id, fix=made))
    background_tasks.add_task(_rebuild_after_choice, draft_id)
    return view


def _rebuild_after_choice(draft_id: str) -> None:
    """Keep an existing pipeline current after responding to the saved choice."""
    from mendel_api.agent import chat

    try:
        chat.rebuild_for_data(draft_id, identity.default_author())
    except Exception:  # noqa: BLE001 — a saved choice must survive a failed pipeline rebuild
        log.exception("rebuild after a data choice on %s failed", draft_id)


@router.post("/{draft_id}/fixes/{index}/keep", operation_id="keepDataFix",
             summary="Keep a fix the AI made: it becomes the person's", responses=REFUSES)
def keep_fix(draft_id: str, index: int) -> AnalysisDataView:
    with session_scope() as db:
        _draft(db, draft_id)
        row = db.get(AnalysisData, draft_id)
        fixes = list(row.fixes or []) if row else []
        if not 0 <= index < len(fixes):
            raise HTTPException(status_code=404, detail=f"no fix {index}")
        fixes[index] = {**fixes[index], "by": "you"}
        row.fixes = fixes
        db.flush()
        return _view(draft_id, row)


@router.post("/{draft_id}/rescan", operation_id="rescanData",
             summary="Read the ticked folders again", responses=REFUSES)
async def rescan(draft_id: str) -> AnalysisDataView:
    """Files added, changed or removed since the last scan are read again; a sample whose files
    are unchanged keeps what it measured (#570)."""
    return await _rescan(draft_id, lambda row: None)


class Cell(BaseModel):
    value: str


@router.put("/{draft_id}/columns/{name}/{sample}", operation_id="setDataCell",
            summary="Set one sample's value in a column", responses=REFUSES)
def set_cell(draft_id: str, name: str, sample: str, body: Cell) -> AnalysisDataView:
    """One cell, so two cells edited one after the other both stand."""
    def keep(row):
        if name not in (row.columns or {}):
            raise HTTPException(status_code=404, detail=f"no column {name}")
        column = {**row.columns[name], sample: body.value.strip()}
        row.columns = {**row.columns, name: column}
    return _change(draft_id, keep)


def _blank(draft_id: str) -> AnalysisData:
    return AnalysisData(draft_id=draft_id, folders=[], scan={}, files=[], samples=[], fixes=[],
                        unfit=[], references=[], columns={})


def _change(draft_id: str, change) -> AnalysisDataView:
    """A change that needs no scan: what a person named or typed."""
    with session_scope() as db:
        _draft(db, draft_id)
        row = db.get(AnalysisData, draft_id)
        if row is None:
            row = _blank(draft_id)
            db.add(row)
        change(row)
        db.flush()
        view = _view(draft_id, row)
    # What a person named or typed changes the facts and inputs: the pipeline is built again.
    from mendel_api.agent import chat
    from mendel_api.services import decisions

    decisions.data_changed(draft_id)
    try:
        chat.rebuild_for_data(draft_id, identity.default_author())
    except Exception:  # noqa: BLE001 — the data is saved; a build that fails says so on Build
        log.exception("rebuild after a data change on %s failed", draft_id)
    return view


class NamedFile(BaseModel):
    path: str
    type_id: str


def _measured_reference(body: NamedFile) -> Reference:
    """The file checked against the data roots and its type against the vocabulary, and its head
    measured: file reads and inspection subprocesses, so never on the event loop (#560).

    A cloud object (#653) is checked by its URI and recorded unmeasured: this API holds no keys
    and never calls Wiener, so the scan the route starts measures it in the worker."""
    from mendel_api.services import registry
    from mendel_api.services.data import files, references

    if body.type_id not in registry.stack().vocabulary.types:
        raise ValueError(coded("MI0224", f"{body.type_id} is not a declared type"))
    if files.is_cloud(body.path):
        rest = body.path.split("://", 1)[1]
        if (not rest or rest.endswith("/") or ".." in rest.split("/")
                or any(c in body.path for c in "\\\n\r\t")):
            raise ValueError(coded("MI0221", f"{body.path} is not a file Comeni can read"))
        return Reference(path=body.path, name=rest.rsplit("/", 1)[-1], type_id=body.type_id,
                         measured=False)
    path = roots.inside_roots(body.path, settings.data_roots)
    if not path.is_file():
        raise ValueError(coded("MI0221", f"{body.path} is not a file Comeni can read"))
    return Reference(path=str(path), name=path.name, type_id=body.type_id,
                     facts=references.measured_facts(files.LocalFile(path)))


@router.post("/{draft_id}/references", operation_id="addReference",
             summary="Add a study-wide file, such as a genome, with its type", responses=REFUSES)
async def add_reference(draft_id: str, body: NamedFile) -> AnalysisDataView:
    """The file is checked against the data roots and its type against the vocabulary, then its
    head is measured like a sample's. It becomes an input the analysis has."""
    made = await run_in_threadpool(_measured_reference, body)

    def keep(row):
        row.references = [*(row.references or []), made.model_dump(mode="json")]
    # Scanned again: a file named as a reference is not a sample any more.
    return await _rescan(draft_id, keep)


@router.delete("/{draft_id}/references/{index}", operation_id="removeReference",
               summary="Remove a study-wide file", responses=REFUSES)
async def remove_reference(draft_id: str, index: int) -> AnalysisDataView:
    def drop(row):
        kept = list(row.references or [])
        if not 0 <= index < len(kept):
            raise HTTPException(status_code=404, detail=f"no reference {index}")
        row.references = kept[:index] + kept[index + 1:]
    return await _rescan(draft_id, drop)


class Column(BaseModel):
    name: str
    values: dict[str, str]


@router.put("/{draft_id}/columns", operation_id="setDataColumn",
            summary="Set a column of the samples table, such as condition or batch",
            responses=REFUSES)
def set_column(draft_id: str, body: Column) -> AnalysisDataView:
    """A column a person types: a condition, a batch, or a fact nothing measured (strandedness),
    which the run's samplesheet then reads. One named after a fact the data measured is refused:
    the measured values are already that column."""
    name = body.name.strip()
    with session_scope() as db:
        row = db.get(AnalysisData, draft_id)
        measured = {f["measurement"] for s in (row.samples if row else []) for f in s["facts"]}
    if not name or name in measured:
        raise ValueError(coded("MI0225", f"{body.name!r} is measured on this data already; "
                                         "choose another name"))

    def keep(row):
        # A column that exists keeps its values: adding it again changes nothing.
        given = dict(body.values) or dict((row.columns or {}).get(name, {}))
        row.columns = {**(row.columns or {}), name: given}
    return _change(draft_id, keep)


class SheetIn(BaseModel):
    """A sample sheet's text: the browser reads the file, so no path is sent."""

    text: str


class SheetJoined(BaseModel):
    data: AnalysisDataView
    report: sheet.SheetReport


@router.post("/{draft_id}/sheet", operation_id="joinSampleSheet",
             summary="Join a sample sheet's columns to the samples table", responses=REFUSES)
def join_sheet(draft_id: str, body: SheetIn) -> SheetJoined:
    """**One change, one rebuild** (#515): every column the sheet adds lands together, matched
    to the samples by name, and the report names what could not be placed
    (`services/data/sheet.py`)."""
    report: list[sheet.SheetReport] = []

    def keep(row):
        measured = {f["measurement"] for s in (row.samples or []) for f in s["facts"]}
        try:
            joined = sheet.join(body.text, samples=[s["name"] for s in (row.samples or [])],
                                measured=measured, columns=row.columns or {})
        except sheet.NotASheet as refused:
            raise HTTPException(status_code=422, detail=str(refused)) from None
        except sheet.NoneMatched as refused:
            raise ValueError(str(refused)) from None
        row.columns = joined.columns
        report.append(joined.report)
    return SheetJoined(data=_change(draft_id, keep), report=report[0])


@router.get("/{draft_id}/bindings", operation_id="readRunBindings",
            summary="A run's inputs, answered from the analysis's data", responses=REFUSES)
def read_bindings(draft_id: str) -> Bindings:
    """Each input the kept pipeline declares, answered by type from the samples and references,
    or `missing` with why. Built now, never stored: the browser sends it to Wiener."""
    from comeni_core import yaml_strict
    from comeni_core.artifact.pipeline import Pipeline

    from mendel_api.services import drafts as draft_service

    with session_scope() as db:
        _draft(db, draft_id)
        row = db.get(AnalysisData, draft_id)
        samples = list(row.samples or []) if row else []
        references = list(row.references or []) if row else []
        columns = dict(row.columns or {}) if row else {}
    path = draft_service.artifact_path(draft_id)
    pipeline = (Pipeline.model_validate(yaml_strict.load(path))
                if path is not None and path.is_file() else None)
    return bind(pipeline, samples, references, columns)


@router.delete("/{draft_id}/fixes/{index}", operation_id="undoDataFix",
               summary="Undo a sample choice using saved measurements", responses=REFUSES)
def undo_fix(draft_id: str, index: int, background_tasks: BackgroundTasks) -> AnalysisDataView:
    from mendel_api.services.data import edits

    view = _view(draft_id, edits.change(draft_id, undo=index))
    background_tasks.add_task(_rebuild_after_choice, draft_id)
    return view
