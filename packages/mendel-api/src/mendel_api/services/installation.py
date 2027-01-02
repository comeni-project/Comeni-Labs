"""The one place an `Installation` is built (spec §8).

**Built per request, never held**: the store is read on every use, and `.env` is read at call
time for the reason `settings.model_access` gives. A test overrides this dependency rather than
monkeypatching the store.
"""

import os

from comeni_core.settings import CATALOGUE, Installation

from mendel_api.services.settings_codec import codec_from_env, key_problem
from mendel_api.services.settings_store import PostgresStore


def _store():
    """The store `installation()` reads. A seam: the suite swaps in an empty one (`conftest.py`),
    so tests that only set the environment keep meaning what they meant before settings."""
    return PostgresStore()


def installation() -> Installation:
    from comeni_core.settings.catalogue import PUBLISHING_TOKEN, PURPOSE_SETTINGS, REGISTRY_RELEASE

    from mendel_api.services import registry_releases, reports
    from mendel_api.services.models import goes_for

    # **Strict, not tolerant**: a secret sealed under a rotated key raises when opened, so
    # the code that uses it learns it cannot be read; the menu shows it as not set, with why.
    inst = Installation(
        CATALOGUE,
        _store(),
        os.environ,
        codec=codec_from_env(os.environ),
        secrets_need=key_problem(os.environ),
    )
    inst.reporters = dict(reports.REPORTERS)
    # Under each task's row, where its text goes (#698).
    inst.notes = {s.key: (lambda s=s: goes_for(inst, s)) for s in PURPOSE_SETTINGS}
    # The registry version row says which release is in use and offers one button (#701).
    inst.notes[REGISTRY_RELEASE.key] = registry_releases.describe
    inst.offers = {REGISTRY_RELEASE.key: registry_releases.offers}
    inst.checks = dict(reports.CHECKS)
    # A token on the worker's environment wins over the one kept here: the row says so.
    inst.notes[PUBLISHING_TOKEN.key] = _worker_token_note
    return inst


def _worker_token_note() -> str | None:
    if os.environ.get("COMENI_FORGE_GITHUB_TOKEN_SET", "").strip() == "set":
        return "A token is set in the worker's environment, and it is used instead of this one."
    return None
