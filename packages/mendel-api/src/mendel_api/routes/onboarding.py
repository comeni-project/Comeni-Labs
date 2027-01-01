"""`/onboarding` — what the setup card reads: what is set up on this install."""

from fastapi import APIRouter
from pydantic import BaseModel

from mendel_api.services import onboarding as service
from mendel_api.services.onboarding import Onboarding

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("", operation_id="readOnboarding",
            summary="What is set up on this install, for the setup card")
def read_onboarding() -> Onboarding:
    return service.onboarding()


class Example(BaseModel):
    draft_id: str


@router.post("/example", operation_id="openExample",
             summary="Open the example analysis for the tour, once")
def open_example() -> Example:
    return Example(draft_id=service.open_example())
