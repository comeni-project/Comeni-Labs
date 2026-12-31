"""The one place Wiener builds its `Installation` (Part H). Read per use, never held, so a
change made on the menu reaches the next sweep; `.env` is read at call time for the same
reason."""

import os

from comeni_core.settings import CATALOGUE, Installation, catalogue
from comeni_core.settings.codec import codec_from_env, key_problem
from comeni_core.settings.declare import IllegalValue

from wiener_api import db, repository
from wiener_api.settings import settings


class Store:
    """Wiener's own stored settings. Running stays reported: `Installation.put` refuses a
    read-only setting before it reaches here.

    **The places to run are rows, not a setting** (keys and one source, decision 2): Settings still
    reads and saves them as one list, and this store turns that list into the `runner` table, so
    a run's place is held by a foreign key. This computer's runs at once is its row's own."""

    def values(self):
        with db.session_scope() as session:
            found = repository.setting_values(session, settings.lab_id)
            rows = repository.places(session, settings.lab_id)
        found[catalogue.RUNNERS.key] = [r.record for r in rows
                                        if r.removed_at is None and r.name != repository.HERE]
        here = next((r.record for r in rows if r.name == repository.HERE), {})
        if here.get("at_once"):
            found[catalogue.AT_ONCE_HERE.key] = str(here["at_once"])
        return found

    def put(self, key, value, by):
        with db.session_scope() as session:
            if key == catalogue.RUNNERS.key:
                blocked = repository.put_places(session, settings.lab_id, list(value or []), by)
                if blocked:
                    raise IllegalValue(f"{', '.join(blocked)} waiting or going; let them end or "
                                       "cancel them first")
            elif key == catalogue.AT_ONCE_HERE.key:
                row = repository.here(session, settings.lab_id, by)
                limit = int(value) if str(value).isdigit() else None
                row.record = {**{k: v for k, v in row.record.items() if k != "at_once"},
                              **({"at_once": limit} if limit else {})}
            else:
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
