"""`/onboarding` — what the setup card reads: what is set up on this install."""

from fastapi import APIRouter

from mendel_api.services import onboarding as service
from mendel_api.services.onboarding import Onboarding

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("", operation_id="readOnboarding",
            summary="What is set up on this install, for the setup card")
def read_onboarding() -> Onboarding:
    return service.onboarding()
