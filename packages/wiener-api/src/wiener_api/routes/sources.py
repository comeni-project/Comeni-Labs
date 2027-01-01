"""Cloud data sources (#516): what Data lists and browses, what Mendel's worker reads to measure
a file, and Settings → Check. **Read-only**: nothing here writes to a source, and a head is
capped at the scan's 4 MB (`sources.HEAD_LIMIT`). Behind the Wiener token like every route."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, JsonValue

from wiener_api import db, repository, sources
from wiener_api.models import SourceCheck
from wiener_api.runners.store import StoreError
from wiener_api.settings import settings

router = APIRouter(prefix="/api/wiener/sources", tags=["sources"])


class SourceView(BaseModel):
    name: str
    label: str
    kind: str
    kind_label: str
    """The kind as a person reads it: *Amazon S3*."""
    uri: str
    """Its root, e.g. `s3://lab-bucket/runs/`: every folder it offers starts with it."""
    checked_at: datetime | None = None
    problems: list[str] = []


class SourceProblem(BaseModel):
    name: str
    why: list[str]


class SourcesPage(BaseModel):
    sources: list[SourceView]
    unusable: list[SourceProblem]


def _source(name: str) -> sources.DataSource:
    found = sources.of_installation().sources.get(name)
    if found is None:
        raise HTTPException(status_code=404, detail=f"no cloud data source {name}")
    return found


def _checks() -> dict:
    with db.session_scope() as session:
        return repository.checks(session, settings.lab_id, SourceCheck)


@router.get("", operation_id="listSources", summary="The cloud data sources Data can read")
def list_sources() -> SourcesPage:
    built, checks = sources.of_installation(), _checks()
    return SourcesPage(
        sources=[SourceView(name=s.name, label=s.label, kind=s.kind, kind_label=s.kind_label,
                            uri=s.uri_root,
                            checked_at=checks.get(s.name, (None, []))[0],
                            problems=checks.get(s.name, (None, []))[1])
                 for _, s in sorted(built.sources.items())],
        unusable=[SourceProblem(name=n, why=[p.what for p in ps])
                  for n, ps in sorted(built.problems.items())])


class Entry(BaseModel):
    name: str
    uri: str
    size: int = 0
    version: str = ""


class Folder(BaseModel):
    """A folder of a source: its sub-folders and its own files, each with its full URI."""

    uri: str
    folders: list[Entry]
    files: list[Entry]


@router.get("/{name}/browse", operation_id="browseSource",
            summary="A folder of a cloud data source: its sub-folders and its files")
def browse(name: str, uri: str = Query(default="")) -> Folder:
    """`uri` empty is the source's root. A URI outside the source is refused (404), as a path
    outside the data roots is."""
    source = _source(name)
    where = uri or source.uri_root
    try:
        key = source.key_of(where.rstrip("/") + "/") if where != source.uri_root else ""
        listed = source.store.list(key)
    except StoreError as failed:
        raise HTTPException(status_code=422, detail=str(failed)) from None
    base = source.uri_root + (key if key else "")
    return Folder(uri=base,
                  folders=[Entry(name=f, uri=f"{base}{f}/") for f in listed.folders],
                  files=[Entry(name=f.name, uri=source.uri_of(f.key), size=f.size,
                               version=f.version) for f in listed.files])


class HeadIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uri: str
    size: int = Field(gt=0, le=sources.HEAD_LIMIT)


@router.post("/{name}/head", operation_id="readSourceHead", response_class=Response,
             summary="The first bytes of one object, for the scan to measure",
             responses={200: {"content": {"application/octet-stream": {}}}})
def read_head(name: str, body: HeadIn) -> Response:
    source = _source(name)
    try:
        data = source.store.head(source.key_of(body.uri), body.size)
    except StoreError as failed:
        raise HTTPException(status_code=422, detail=str(failed)) from None
    return Response(content=data[:body.size], media_type="application/octet-stream")


class Checked(BaseModel):
    name: str
    ok: bool
    problems: list[str]


@router.post("/{name}/check", operation_id="checkSource",
             summary="Whether a cloud data source can be listed and read now")
def check_source(name: str) -> Checked:
    problems = [p.what for p in _source(name).check()]
    with db.session_scope() as session:
        repository.record_check(session, settings.lab_id, SourceCheck, name, datetime.now(UTC),
                                problems)
    return Checked(name=name, ok=not problems, problems=problems)


class Unsaved(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record: dict[str, JsonValue]


@router.post("/check", operation_id="checkUnsavedSource",
             summary="Whether a cloud data source would work, before it is saved")
def check_unsaved(body: Unsaved) -> Checked:
    """As a saved one is checked; a secret left empty is the stored source's of that name."""
    from comeni_core.settings import catalogue

    from wiener_api.services.installation import installation

    record = dict(body.record)
    name = str(record.get("name") or "")
    stored = next((r for r in installation().get(catalogue.SOURCES) or []
                   if r and r.get("name") == name), None)
    if stored:
        for field in catalogue.SOURCES.fields:
            if field.kind.value == "secret" and record.get(field.field_name) in (None, ""):
                record[field.field_name] = stored.get(field.field_name)
    built = sources.configured([record])
    if name not in built.sources:
        why = [p.what for p in built.problems.get(name, [])] or ["this source could not be built"]
        return Checked(name=name, ok=False, problems=why)
    problems = [p.what for p in built.sources[name].check()]
    return Checked(name=name, ok=not problems, problems=problems)
