"""`/pipeline/drafts/{id}/download` — a kept pipeline, with what the person chose to take.

Beside `/bundle`, not instead of it: that zip is what a run is sent, and Wiener names a pipeline by
its content, so nobody's choices may change it.
"""

from typing import Annotated

from comeni_core.zipstream import stream
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from mendel_api.refusals import REFUSES
from mendel_api.services.download import assemble
from mendel_api.services.download.assemble import DownloadOptionView, DownloadRefused
from mendel_api.services.download.base import Subject

router = APIRouter(prefix="/pipeline/drafts", tags=["pipeline"])


def _subject(draft_id: str) -> Subject:
    try:
        return assemble.subject(draft_id)
    except KeyError:
        raise HTTPException(
            status_code=404, detail=f"nothing has been kept under draft {draft_id}") from None


@router.post("/{draft_id}/download/options", operation_id="readDownloadOptions",
            summary="What a download of this pipeline may hold", responses=REFUSES)
def options(draft_id: str) -> list[DownloadOptionView]:
    """Each choice in the menu's order, with what it would add here or why it cannot.

    **A `POST`, because it may keep the pipeline.** A download is of a kept one, as a run is: a
    draft never kept, or changed since, is kept now, or refused as `keep` refuses. One that is as it
    was kept is not written again, so a file somebody opened downloads exactly as it was."""
    from mendel_api.services import drafts
    from mendel_api.services import session as authoring_session

    try:
        if not drafts.up_to_date(draft_id):
            drafts.keep(draft_id, ai=authoring_session.ai_for_draft(draft_id))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"no draft {draft_id}") from None
    return assemble.listing(_subject(draft_id))


@router.get("/{draft_id}/download", operation_id="downloadPipeline",
            summary="The kept pipeline as a zip, holding what was chosen",
            response_class=StreamingResponse,
            responses={**REFUSES, 200: {"content": {"application/zip": {}}}})
def download(draft_id: str,
             include: Annotated[list[str] | None, Query()] = None) -> StreamingResponse:
    """`include` repeats, one option each; without it, the options that are on by default.

    Written as it is sent, so its size costs no disk and little memory. Every file is found and
    checked first: a choice that cannot be met is a 422, never half a zip."""
    subject = _subject(draft_id)
    try:
        entries = assemble.build(subject, include)
    except DownloadRefused as why:
        raise HTTPException(status_code=422, detail=str(why)) from None
    return StreamingResponse(
        stream(entries), media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="pipeline-{draft_id[:8]}.zip"',
                 # The proxy passes it on as it comes, rather than storing gigabytes first.
                 "X-Accel-Buffering": "no"})
