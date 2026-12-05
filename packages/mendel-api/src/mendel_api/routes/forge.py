"""`/forge` — the forge's catalogue of upstream modules (forge part 1, #362).

Read-only apart from asking for a sync. Nothing here writes the registry: forging, pull requests
and releases are later parts, each behind a person's approval.
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated

from comeni_core.diagnostics import coded
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from mendel_forge.state import State
from pydantic import BaseModel

from mendel_api import jobs
from mendel_api.identity import default_author
from mendel_api.refusals import REFUSES, Refusal
from mendel_api.services import (
    catalogue,
    forge_constructors,
    forge_context,
    forge_publish,
    forge_releases,
    forge_review,
    forge_rule_preview,
    forge_tests,
    forging,
)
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


# ═══ Forging (forge MVP 3, #364) ══════════════════════════════════════════════════════════════


class StartBody(BaseModel):
    model_config = {"extra": "forbid"}

    source: str
    path: str
    reforge: str | None = None
    """The contract id of an imported tool to re-forge from."""


class MessageBody(BaseModel):
    model_config = {"extra": "forbid"}

    content: str
    item: str | None = None
    """The item the message is about, if any."""


def _unknown(adaptation_id: str) -> HTTPException:
    return HTTPException(status_code=404, detail=coded(
        "MF0510", f"no adaptation {adaptation_id!r}"))


@router.post(
    "/adaptations",
    operation_id="startAdaptation",
    summary="Start forging a module from the catalogue",
    status_code=201,
    responses=REFUSES,
)
def start_adaptation(body: StartBody) -> forging.AdaptationView:
    try:
        return forging.start(body.source, body.path, default_author(), body.reforge)
    except forging.NotForgeable as source:
        raise HTTPException(status_code=409, detail=coded(
            "MF0533", f"{source.args[0]} ships no Nextflow module to forge from")) from None
    except KeyError as missing:
        raise HTTPException(status_code=404, detail=coded(
            "MF0503", f"no module or tool {missing.args[0]!r} to forge from")) from None


@router.get("/adaptations", operation_id="listAdaptations", summary="Open adaptations")
def list_adaptations() -> forging.AdaptationList:
    return forging.summaries()


@router.get(
    "/adaptations/{adaptation_id}",
    operation_id="readAdaptation",
    summary="An adaptation: its pieces, items, revisions and chat",
    responses=REFUSES,
)
def read_adaptation(adaptation_id: str) -> forging.AdaptationView:
    try:
        return forging.read(adaptation_id)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.get("/adaptations/{adaptation_id}/constructors", operation_id="readForgeConstructors",
            summary="Fields and source channels for writing a forge item", responses=REFUSES)
def read_constructors(adaptation_id: str) -> forge_constructors.Constructors:
    try:
        return forge_constructors.read(adaptation_id)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.post("/adaptations/{adaptation_id}/rule-preview", operation_id="previewForgeRule",
             summary="Try a stored rule with hypothetical facts; changes nothing",
             responses=REFUSES)
def preview_rule(
    adaptation_id: str, body: forge_rule_preview.PreviewBody,
) -> forge_rule_preview.Preview:
    try:
        return forge_rule_preview.read(adaptation_id, body)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.get("/adaptations/{adaptation_id}/reviews", operation_id="readForgeReviews",
            summary="Reviewer advice for current revisions", responses=REFUSES)
def read_reviews(adaptation_id: str) -> list[forge_review.ReviewView]:
    try:
        return forge_review.read(adaptation_id)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.get("/adaptations/{adaptation_id}/context", operation_id="readForgeContext",
            summary="Evidence behind a question", responses=REFUSES)
def read_context(adaptation_id: str, item: str) -> forge_context.QuestionContext:
    try:
        return forge_context.read(adaptation_id, item)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.post(
    "/adaptations/{adaptation_id}/commands",
    operation_id="commandAdaptation",
    summary="A person's decision on one item: answer, write, approve, change, reject, remove",
    responses=REFUSES,
)
async def command_adaptation(adaptation_id: str,
                             body: forging.CommandBody) -> forging.AdaptationView:
    try:
        view = await asyncio.to_thread(forging.act, adaptation_id, forging.person(
            body.move, body.item, expected=body.expected, value=body.value,
            because=body.because))
        if body.move in {"answer", "approve", "write", "change"}:
            return await forging.continue_after_decision(adaptation_id, body.item.split(":", 1)[0])
        return view
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.post(
    "/adaptations/{adaptation_id}/messages",
    operation_id="messageAdaptation",
    summary="Say something to the AI about this tool, or about one item",
    status_code=202,
    responses=REFUSES,
)
async def message_adaptation(adaptation_id: str, body: MessageBody) -> forging.MessageView:
    try:
        return await forging.say(adaptation_id, body.content, body.item, default_author())
    except KeyError:
        raise _unknown(adaptation_id) from None


class DraftBody(BaseModel):
    model_config = {"extra": "forbid"}

    piece: str


@router.post(
    "/adaptations/{adaptation_id}/draft",
    operation_id="draftAdaptationPiece",
    summary="Ask the AI to draft the next piece",
    status_code=202,
    responses=REFUSES,
)
async def draft_adaptation_piece(adaptation_id: str, body: DraftBody) -> SyncQueued:
    try:
        return SyncQueued(queued=await forging.ask_to_draft(adaptation_id, body.piece))
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.get(
    "/adaptations/{adaptation_id}/events",
    operation_id="readAdaptationEvents",
    summary="What the AI did, in order, after a point",
)
def read_adaptation_events(adaptation_id: str, after: int = 0) -> list[forging.EventView]:
    return forging.events(adaptation_id, after)


async def _following(adaptation_id: str, after: int) -> AsyncIterator[str]:
    """Each new event as it lands, then `end` once nothing is at work and all has been sent. A
    worker writes these from another process, so the record is the channel."""
    seen = after
    while True:
        idle = not await asyncio.to_thread(forging.working, adaptation_id)
        found = await asyncio.to_thread(forging.events, adaptation_id, seen)
        for event in found:
            seen = event.seq
            yield f"data: {event.model_dump_json()}\n\n"
        if idle:
            yield "event: end\ndata: {}\n\n"
            return
        await asyncio.sleep(FOLLOW_SECONDS)


@router.get(
    "/adaptations/{adaptation_id}/events/stream",
    operation_id="followAdaptationEvents",
    summary="What the AI does as it does it, as server-sent events",
    response_class=StreamingResponse,
)
async def follow_adaptation_events(adaptation_id: str, after: int = 0) -> StreamingResponse:
    return StreamingResponse(_following(adaptation_id, after), media_type="text/event-stream")


@router.post(
    "/adaptations/{adaptation_id}/assemble",
    operation_id="assembleAdaptation",
    summary="Write the draft layer and prove it loads and conforms",
    responses=REFUSES,
)
def assemble_adaptation(adaptation_id: str) -> forging.AssemblyView:
    try:
        return forging.assemble(adaptation_id)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.post(
    "/adaptations/{adaptation_id}/tests",
    operation_id="runAdaptationTests",
    summary="Run the assembled draft's tests as Wiener runs",
    status_code=202,
    responses=REFUSES,
)
async def run_adaptation_tests(adaptation_id: str) -> forging.AdaptationView:
    try:
        return await forge_tests.start(adaptation_id)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.post(
    "/adaptations/{adaptation_id}/publish",
    operation_id="publishAdaptation",
    summary="Open a pull request on the registry with a proven draft",
    status_code=202,
    responses=REFUSES,
)
async def publish_adaptation(adaptation_id: str) -> forging.AdaptationView:
    try:
        return await forge_publish.start(adaptation_id)
    except KeyError:
        raise _unknown(adaptation_id) from None


@router.post(
    "/adaptations/{adaptation_id}/approve",
    operation_id="approveAdaptation",
    summary="Merge the adaptation's pull request; refused unless registry CI is green",
    status_code=202,
    responses=REFUSES,
)
async def approve_adaptation(adaptation_id: str) -> forging.AdaptationView:
    try:
        return await forge_publish.approve(adaptation_id, default_author())
    except KeyError:
        raise _unknown(adaptation_id) from None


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


@router.delete(
    "/adaptations/{adaptation_id}",
    operation_id="abandonAdaptation",
    summary="Abandon an adaptation; its record is kept",
    status_code=204,
    responses=REFUSES,
)
def abandon_adaptation(adaptation_id: str) -> None:
    try:
        forging.abandon(adaptation_id)
    except KeyError:
        raise _unknown(adaptation_id) from None
