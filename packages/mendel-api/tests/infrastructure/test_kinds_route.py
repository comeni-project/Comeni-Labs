"""Mendel serves every provider's words (audit 4, X15), and discovery takes only a provider it
offers whose server can be asked."""

import pytest
from comeni_core.settings.providers import PROVIDERS
from mendel_api.routes.kinds import read_kinds
from mendel_api.routes.model_setup import ConnectionDraft
from pydantic import ValidationError


def test_every_provider_is_served():
    served = read_kinds().providers
    assert [p.id for p in served] == [p.id for p in PROVIDERS]
    assert all(p.label and p.prefix for p in served)


def test_the_browser_tests_read_what_is_served():
    import json

    from support.paths import ROOT

    recorded = json.loads((ROOT / "frontend/src/testing/mendel-kinds.json").read_text())
    assert recorded == read_kinds().model_dump(mode="json")


def test_discovery_refuses_a_subscription_and_takes_every_probed_provider():
    with pytest.raises(ValidationError, match="MI0236"):
        ConnectionDraft(server="hosted", provider="chatgpt", endpoint="https://chatgpt.com")
    with pytest.raises(ValidationError, match="MI0236"):
        ConnectionDraft(server="hosted", provider="nomad", endpoint="https://example.org")
    for p in PROVIDERS:
        if p.probed:
            ConnectionDraft(server=p.server, provider=p.id, endpoint="https://example.org/v1")


def test_each_provider_says_which_logo_the_browser_draws():
    """A provider's card shows its own logo, from the one set the browser ships; a server the lab
    runs itself has none and keeps its letters."""
    logos = {p.id: p.logo for p in read_kinds().providers}
    assert logos == {"custom": None, "ollama": "ollama", "lmstudio": "lmstudio", "openai": "openai",
                     "anthropic": "anthropic", "gemini": "gemini", "openrouter": "openrouter",
                     "chatgpt": "openai"}
