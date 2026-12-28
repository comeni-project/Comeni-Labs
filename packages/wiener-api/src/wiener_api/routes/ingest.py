"""Where the head process posts. **Not on the public app** — `docs/design/wiener.md` §13.1.

This app is bound separately and every request carries a per-run secret Wiener generated at
launch and put in the weblog URL. A route the head process can reach is not a route the
internet may reach just because it exists — which is the defect Plan 3A phase 6 deleted a whole
transport over, arriving one release later in a different package.
"""

import logging
from typing import Any

from comeni_core.diagnostics import coded
from fastapi import APIRouter, Body, FastAPI, HTTPException
from pydantic import ValidationError

from wiener_api import db
from wiener_api.services.projection import record
from wiener_api.settings import settings

router = APIRouter()
log = logging.getLogger(__name__)


@router.post("/events/{run_id}/{secret}", status_code=204)
def ingest(run_id: str, secret: str, payload: dict[str, Any] = Body(...)) -> None:  # noqa: B008
    """**A plain `def`** (issue 282): the work is blocking database calls, and as `async def`
    it held the one event loop while it ran, so every other post waited behind it. FastAPI
    runs a `def` route in its thread pool; two posts for one run are then ordered by the run
    row's lock (`projection.next_seq`), not by the loop."""
    with db.session_scope() as session:
        from wiener_api import repository

        row = repository.run(session, settings.lab_id, run_id)
        # 404 rather than 403: a wrong secret must not confirm that the run exists.
        if row is None or row.ingest_secret != secret:
            raise HTTPException(status_code=404)
        try:
            record(session, settings.lab_id, run_id, payload)
        except ValueError as refused:
            # **Refused, answered and logged** (audit 5): it was an unhandled 500, and nothing
            # said which run's events were being turned away. Field names only, never values:
            # a task's fields carry sample names and paths.
            if isinstance(refused, ValidationError):
                where = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}"
                                  for e in refused.errors(include_input=False, include_url=False))
                text = coded("MW0003", f"this event's fields are not what Nextflow sends: {where}")
            else:
                text = str(refused)
            log.warning("run %s: an event was refused: %s", run_id, text)
            raise HTTPException(status_code=422, detail=text) from None


def create_ingest_app() -> FastAPI:
    """Its own app, with no OpenAPI document: nothing about this surface is public."""
    app = FastAPI(title="wiener-ingest", openapi_url=None)
    app.include_router(router)
    return app
