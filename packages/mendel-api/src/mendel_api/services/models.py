"""Which model answers each call (spec §6).

**Every call names its purpose**, and `PURPOSES` maps it to a setting in Settings → Models. The
fallback is the purpose's own model, then the default, then the environment as it was read
before settings existed — so an installation configured only by `.env`, including the
deprecated `MENDEL_*` names, behaves exactly as it did.

**Invariant 13:** a connection becomes a `ModelAccess` the same way whatever its server is. Only
`goes_for`, a note for a person, reads the server kind.
"""

from collections.abc import Mapping

from comeni_ai import ModelAccess
from comeni_ai.access import MODEL
from comeni_core.settings import FROM_ENV, Installation, Setting
from comeni_core.settings import catalogue as c
from comeni_core.settings.declare import TUNING

PURPOSES: dict[tuple[str, str], Setting] = {
    ("builder", "goal"): c.MODEL_WANT,
    ("builder", "family"): c.MODEL_WANT,
    ("builder", "chat"): c.MODEL_TALK,
    ("builder", "gap"): c.MODEL_TALK,
    ("builder", "ask"): c.MODEL_TALK,
    ("builder", "tier4"): c.MODEL_TIER4,
    ("builder", "readback"): c.MODEL_READBACK,
    ("builder", "characterise_family"): c.MODEL_TALK,
    ("builder", "characterise"): c.MODEL_TALK,
    # The builder agent's loop (#463): the talking model, which reached tool calls natively on
    # the subscription route (`docs/notes/agent-tool-calling-check.md`).
    ("builder", "agent"): c.MODEL_TALK,
    ("forge", "analysis"): c.MODEL_FORGE,
    ("forge", "implementation"): c.MODEL_FORGE,
    ("forge", "repair"): c.MODEL_FORGE,
    ("forge", "chat"): c.MODEL_FORGE,
    ("forge", "review"): c.MODEL_FORGE_REVIEW,
    ("forge", "agent"): c.MODEL_FORGE,
    ("forge", "compaction"): c.MODEL_FORGE,
}


def _access(inst: Installation, choice: dict, env: Mapping[str, str]) -> ModelAccess | None:
    record = inst.record(c.CONNECTIONS, choice["connection"])
    if record is None:
        return None
    # `from_env` with the chosen model reads the timeout and temperature the same way the
    # environment lane always has; the connection then supplies where and with what key.
    base = ModelAccess.from_env({**env, MODEL: choice["model"]})
    assert base is not None
    # The choice's own tuning (#457) wins over the environment's, for this purpose only.
    base = base.model_copy(update={k: choice[k] for k in TUNING if k in choice})
    if choice["connection"] == FROM_ENV:
        return base
    key = record.get("key")  # a `SecretStr`, or None: opened only here, at the call (spec §8)
    return base.model_copy(
        update={
            "api_key": key.get_secret_value() if key is not None else None,
            "base_url": record.get("endpoint") or None,
        }
    )


def access_for(
    inst: Installation, env: Mapping[str, str], agent: str | None = None, purpose: str | None = None
) -> ModelAccess | None:
    setting = PURPOSES.get((agent, purpose))
    if setting is not None and not setting.inherit_default:
        choice = inst.get(setting)
        return _access(inst, choice, env) if isinstance(choice, dict) else None
    if agent is None:
        order = [c.DEFAULT_MODEL, *c.PURPOSE_SETTINGS]
    else:
        order = [PURPOSES[(agent, str(purpose))], c.DEFAULT_MODEL] if purpose else [c.DEFAULT_MODEL]
    for setting in order:
        choice = inst.get(setting)
        if isinstance(choice, dict):
            found = _access(inst, choice, env)
            if found is not None:
                return found
    return ModelAccess.from_env(env)


def _goes(endpoint: str | None, server: str | None, model: str) -> str:
    """Where a purpose's data goes. **Decided by the endpoint**, as *test* decides it: no endpoint
    is a provider, whatever the Server field says (review C1). A hosted server with an endpoint is
    a provider reached at a custom address."""
    if not endpoint or server == "hosted":
        return f"goes to {model.split('/', 1)[0]}"
    return "stays on this computer or your network"


def goes_for(inst: Installation, setting: Setting) -> str:
    """Where one task's text goes, said under its row (#698). **The fallback is the one the calls
    take**: with nothing chosen, the environment as `ModelAccess.from_env` reads it, old names
    included — a page saying *nothing is sent* while calls are sent would be false (review M5)."""
    default = inst.get(c.DEFAULT_MODEL)
    choice = inst.get(setting) or (default if setting.inherit_default else None)
    record = inst.record(c.CONNECTIONS, choice["connection"]) if choice else None
    if not setting.inherit_default and record is None:
        return "turned off: nothing is sent"
    if record is not None:
        return _goes(record.get("endpoint"), record.get("server"), choice["model"])
    legacy = ModelAccess.from_env(inst.env)
    if legacy is not None:
        return _goes(legacy.base_url, None, legacy.model)
    return "no model yet: nothing is sent"
