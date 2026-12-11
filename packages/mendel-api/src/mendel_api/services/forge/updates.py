"""The forge's update check (forge plan, slice 4): what upstream changed in the modules the
registry holds, and which proposals to open or move forward.

**Only while the forge is switched on**, at startup and once a day after the catalogue's sync.
The decision is `mendel_forge.proposals.policy.decide`, pure: this reads its inputs (what the
registry holds, each module's newest upstream commit, the installation's settings, the open
proposals, the time) and acts on its answer. New imports are a person's: this never opens one.
"""

import logging
from datetime import UTC, datetime, timedelta

from comeni_core.settings import catalogue as c
from mendel_forge.nfcore.history import NfCoreHistory
from mendel_forge.proposals.policy import Open, Rebase, Settings, Upstream, decide
from mendel_forge.source import SourceUnavailable
from mendel_forge.state import held as held_modules

from mendel_api.services import registry
from mendel_api.services.forge import proposals, store
from mendel_api.services.installation import installation
from mendel_api.settings import settings

log = logging.getLogger(__name__)


def _tools(text: object) -> frozenset[str]:
    return frozenset(t.strip() for t in str(text or "").split(",") if t.strip())


def policy_settings() -> Settings:
    found = installation()
    return Settings(cooldown=timedelta(days=float(found.get(c.FORGE_COOLDOWN) or 0)),
                    limit=int(found.get(c.FORGE_LIMIT) or 0),
                    ignored=_tools(found.get(c.FORGE_IGNORED)),
                    pinned=_tools(found.get(c.FORGE_PINNED)))


def decided(now: datetime | None = None) -> list[Open | Rebase]:
    """What the policy says now, without acting on it: also what *Held* shows."""
    held = list(held_modules(registry.stack()).values())
    history = NfCoreHistory(settings.forge_cache / "nf-core-modules")
    try:
        heads = history.heads({h.upstream_path for h in held})
    except SourceUnavailable as error:
        log.warning("no upstream history to check updates against: %s", error)
        return []
    upstream = [Upstream(path=path, commit=sha, at=at) for path, (sha, at) in sorted(heads.items())]
    return decide(held, upstream, policy_settings(), store.open_proposals(),
                  now or datetime.now(UTC))


async def check() -> list[str]:
    """Act on the policy: open each update (and queue its drafting turn), move each open one
    forward. Returns the proposals touched."""
    from mendel_api.services.forge import drafting

    if not settings.forge:
        return []
    touched = []
    for found in decided():
        if isinstance(found, Open):
            opened = proposals.open_update(found)
            await drafting.draft(opened.id)
            touched.append(opened.id)
        else:
            proposals.rebase(found.proposal_id, found.change)
            touched.append(found.proposal_id)
    return touched
