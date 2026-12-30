"""The one place Wiener builds its `Installation` (Part H). Read per use, never held, so a
change made on the menu reaches the next sweep; `.env` is read at call time for the same
reason."""

import os

from comeni_core.settings import CATALOGUE, Installation, catalogue
from comeni_core.settings.codec import codec_from_env, key_problem

from wiener_api import db, repository
from wiener_api.settings import settings


class Store:
    """Wiener's own stored settings. Running stays reported: `Installation.put` refuses a
    read-only setting before it reaches here."""

    def values(self):
        with db.session_scope() as session:
            return repository.setting_values(session, settings.lab_id)

    def put(self, key, value, by):
        with db.session_scope() as session:
            repository.put_setting(session, settings.lab_id, key, value, by)


def _reporters() -> dict:
    return {
        "running.runtime": lambda: settings.container_profile,
        "running.token": lambda: (
            "a token is required" if settings.api_token
            else "open: anyone who can reach this API can submit runs"
        ),
        "running.telemetry": lambda: "on" if settings.otlp_endpoint else "off",
    }


LOST_AFTER_FALLBACK_MINUTES = 30


def lost_after_ms() -> int:
    """When a quiet run is called lost, as chosen in Settings: read at each check, so a change
    reaches the next heartbeat."""
    chosen = str(installation().get(catalogue.LOST_AFTER))
    minutes = int(chosen) if chosen.isdigit() else LOST_AFTER_FALLBACK_MINUTES
    return minutes * 60 * 1000


def installation() -> Installation:
    """With the same sealing as Mendel's (`COMENI_SETTINGS_KEY`): a runner's credentials are
    stored sealed and opened only by the worker that launches (#618, safety audit D3)."""
    return Installation(CATALOGUE, Store(), os.environ, codec_from_env(os.environ),
                        server="wiener", secrets_need=key_problem(os.environ),
                        reporters=_reporters())
