"""`/forge` — the forge's catalogue of upstream modules (forge part 1, #362).

Read-only apart from asking for a sync. Nothing here writes the registry: forging, pull requests
and releases are later parts, each behind a person's approval.
"""

from typing import Annotated

from comeni_core.diagnostics import coded
from fastapi import APIRouter, HTTPException, Query
from mendel_forge.state import State
from pydantic import BaseModel

from mendel_api import jobs
from mendel_api.identity import default_author
from mendel_api.refusals import REFUSES, Refusal
from mendel_api.services import catalogue, forge_releases
from mendel_api.services.catalogue import CataloguePage, ModuleDetail, Sort

router = APIRouter(prefix="/forge", tags=["forge"])

FOLLOW_SECONDS = 0.5
"""How often a stream looks for new events: quick to a person, cheap to the database."""


class SyncQueued(BaseModel):
    queued: bool
    """`False` when a sync is already running or queued: nothing new was started."""


@router.get(
    "/catalogue",
    operation_id="readCatalogue",
    summary="Upstream modules against the registry, filtered, searched and paged",
)
def read_catalogue(
    state: Annotated[list[State], Query()] = [],  # noqa: B006
    topic: Annotated[list[str], Query()] = [],  # noqa: B006 — FastAPI copies query defaults
    no_topic: bool = False,
    suite: Annotated[list[str], Query()] = [],  # noqa: B006
    reads: Annotated[list[str], Query()] = [],  # noqa: B006
    makes: Annotated[list[str], Query()] = [],  # noqa: B006
    mentioned: bool = False,
    source: Annotated[list[str], Query()] = [],  # noqa: B006
    q: str | None = None,
    sort: Sort = Sort.BEST,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> CataloguePage:
    filters = catalogue.Filters(states=state, topics=topic, no_topic=no_topic, suites=suite,
                                reads=reads, makes=makes, mentioned=mentioned, sources=source, q=q)
    return catalogue.read_page(filters, sort=sort, offset=offset, limit=limit)


@router.get(
    "/catalogue/flow",
    operation_id="readCatalogueFlow",
    summary="How the file formats on show connect, under the same filters",
)
def read_catalogue_flow(
    show_reads: Annotated[list[str], Query()] = [],  # noqa: B006
    show_makes: Annotated[list[str], Query()] = [],  # noqa: B006
    state: Annotated[list[State], Query()] = [],  # noqa: B006
    topic: Annotated[list[str], Query()] = [],  # noqa: B006
    no_topic: bool = False,
    suite: Annotated[list[str], Query()] = [],  # noqa: B006
    mentioned: bool = False,
    source: Annotated[list[str], Query()] = [],  # noqa: B006
    q: str | None = None,
) -> list[catalogue.FormatLink]:
    filters = catalogue.Filters(states=state, topics=topic, no_topic=no_topic, suites=suite,
                                mentioned=mentioned, sources=source, q=q)
    return catalogue.read_flow(filters, show_reads, show_makes)


@router.get(
    "/unreachable",
    operation_id="readUnreachableWants",
    summary="What analyses want that nothing in the registry makes, and how many ask",
)
def read_unreachable_wants() -> catalogue.UnreachableWants:
    return catalogue.unreachable_wants()


@router.get(
    "/catalogue/{source}/{path:path}",
    operation_id="readCatalogueModule",
    summary="One upstream module: everything its source declares, and its state",
    responses=REFUSES,
)
def read_catalogue_module(source: str, path: str) -> ModuleDetail:
    try:
        return catalogue.read_module(source, path)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=coded("MF0503", f"no module {path!r} from {source} in the catalogue"),
        ) from None


@router.post(
    "/catalogue/sync",
    operation_id="syncCatalogue",
    summary="Sync the catalogue from its source now",
    status_code=202,
    responses={**REFUSES, 503: {"model": Refusal, "description": "The job queue is down."}},
)
async def sync_catalogue() -> SyncQueued:
    if catalogue.sync_running():
        return SyncQueued(queued=False)
    try:
        queued = await jobs.enqueue("sync_catalogue_job", job_id=catalogue.sync_job_id())
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=coded("MF0502", f"the sync could not be queued: {error}"),
        ) from error
    return SyncQueued(queued=queued)


class Refreshed(BaseModel):
    syncing: bool
    """Whether the catalogue is syncing now: a source was a day old, or a sync was running."""


@router.post(
    "/catalogue/refresh",
    operation_id="refreshCatalogue",
    summary="Bring the Registry up to date if it is a day old: the catalogue and the release",
    responses={**REFUSES, 503: {"model": Refusal, "description": "The job queue is down."}},
)
async def refresh_catalogue() -> Refreshed:
    """Asked by the Registry page as it opens; the server decides what is due."""
    try:
        return Refreshed(syncing=await catalogue.refresh())
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=coded("MF0502", f"the refresh could not be queued: {error}"),
        ) from error


# ═══ Releases ═══════════════════════════════════════════════════════════════════════════════


class ReleaseBody(BaseModel):
    model_config = {"extra": "forbid"}

    version: str
    notes: str


@router.get("/releases", operation_id="readReleases", summary="What is unreleased, and releases")
def read_releases() -> forge_releases.ReleasesPage:
    return forge_releases.overview()


@router.post(
    "/releases",
    operation_id="cutRelease",
    summary="Tag and publish a registry release; refused unless main is green",
    status_code=202,
    responses=REFUSES,
)
async def cut_release(body: ReleaseBody) -> forge_releases.ReleasesPage:
    return await forge_releases.start(body.version, body.notes, default_author())
