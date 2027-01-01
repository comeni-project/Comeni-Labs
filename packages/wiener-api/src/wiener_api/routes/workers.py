"""Whether a worker is here: every install starts one, so this asks whether it is alive now.

Its own route, apart from the places (`listRunners`): the places are the database's and answer at
once, and this is Redis's, asked only when it changes what a page says.
"""

from fastapi import APIRouter
from pydantic import BaseModel

from wiener_api.services import control

router = APIRouter(prefix="/api/wiener/workers", tags=["runners"])


class Workers(BaseModel):
    present: bool | None
    """Whether a worker is here to start queued runs; `None` when Redis cannot say. Without one,
    runs wait in the queue and nothing starts them (the run queue in Postgres, goal 7)."""


@router.get("", operation_id="readWorkers", summary="Whether a worker is here to start queued runs")
async def read_workers() -> Workers:
    """Asked as Home does, only while runs wait: with nothing queued, it changes nothing shown."""
    present = await control.present_hosts()
    return Workers(present=None if present is None else bool(present))
