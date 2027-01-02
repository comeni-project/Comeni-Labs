"""`/onboarding` — what the setup card reads: what is set up on this install."""

from fastapi import APIRouter, HTTPException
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


@router.get("/example/data", operation_id="readExampleData",
            summary="The example's test data as it stands, for the tour's Run the example")
def read_example_data() -> service.ExampleDataView:
    return service.example_data_view()


@router.post("/example/data", operation_id="downloadExampleData", status_code=202,
             summary="Download the example's test data into the references folder")
async def download_example_data() -> service.ExampleDataView:
    from mendel_api import jobs

    view = service.example_data_view()
    if not view.offered:
        raise HTTPException(status_code=409, detail="no references folder is configured here")
    if view.status.state != "ready":
        await jobs.enqueue("download_example_data", job_id="example-data")
    return view
