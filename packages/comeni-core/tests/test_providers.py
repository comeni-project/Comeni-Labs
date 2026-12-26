"""One class per model provider (audit 4, X15): the browser kept its own preset table, the
probe its own prefix and header rules, and setup its own detection hosts."""

from comeni_core.settings import catalogue
from comeni_core.settings.providers import PROVIDERS, provider_of


def _options():
    field = next(f for f in catalogue.CONNECTIONS.fields if f.key == "connection.provider")
    return [(o.value, o.label) for o in field.options]


def test_the_catalogue_offers_every_provider():
    assert PROVIDERS and _options() == [(p.id, p.label) for p in PROVIDERS]


def test_custom_prefix_follows_its_server():
    custom = provider_of("custom")
    assert custom.prefix("ollama") == "ollama_chat/"
    assert custom.prefix("openai_compatible") == custom.prefix("hosted") == "openai/"


def test_the_hosted_hosts_are_the_providers():
    hosts = {p.host() for p in PROVIDERS} - {None}
    assert hosts == {"api.openai.com", "api.anthropic.com", "generativelanguage.googleapis.com",
                     "openrouter.ai", "chatgpt.com"}
