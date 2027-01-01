"""Mendel's vocabularies, served (audit 4, X15): the browser reads each provider's words from
here and keeps no preset table of its own."""

from comeni_core.settings.providers import PROVIDERS
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

router = APIRouter(tags=["kinds"])


class ProviderView(BaseModel):
    """A provider a person can connect, as the setup form offers it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    label: str
    category: str
    mark: str
    server: str
    endpoint: str
    detail: str
    docs: str
    key_url: str
    prefix: str
    """The prefix its listed models get, at its own server."""
    probed: bool
    """Its models are listed by asking its server; `False` for a subscription."""
    detects: bool
    """A running local server of it can be looked for."""
    custom: bool
    """The person gives its address and says what it speaks."""
    logo: str | None
    """Which logo its card shows; `None` keeps `mark`."""


class MendelKinds(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    providers: list[ProviderView]


@router.get("/kinds", operation_id="readKinds", summary="Mendel's kinds and their words")
def read_kinds() -> MendelKinds:
    return MendelKinds(providers=[ProviderView(
        id=p.id, label=p.label, category=p.category, mark=p.mark, server=p.server,
        endpoint=p.endpoint, detail=p.detail, docs=p.docs, key_url=p.key_url,
        prefix=p.prefix(p.server), probed=p.probed, detects=bool(p.detect), custom=p.custom,
        logo=p.logo)
        for p in PROVIDERS])
