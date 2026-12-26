"""Every provider's listed models are called through a dialect of their own (audit 4, X15)."""

from comeni_ai.dialects import GENERIC, dialect_of
from comeni_core.settings.providers import PROVIDERS


def test_every_provider_prefix_has_a_dialect():
    assert PROVIDERS
    for p in PROVIDERS:
        assert dialect_of(p.prefix(p.server) + "m") is not GENERIC, p.id
