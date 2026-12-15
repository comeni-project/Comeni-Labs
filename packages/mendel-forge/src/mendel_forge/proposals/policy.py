"""Which updates to open, and which open proposals to move forward: the update policy.

Pure: what the registry holds, what upstream has, the installation's settings, the proposals
already open, and the time are all inputs; the answer is sorted, so the same inputs always give
the same list.

- A held module changed when upstream's commit differs from the one the registry holds, whatever
  the tool's version says (the operator's answer, 2026-12-10).
- Changes are grouped by tool, and a tool waits until its newest change is older than the
  cooldown, so a burst of upstream commits settles into one proposal.
- An ignored or pinned tool is skipped: a pin holds the tool where it is.
- A tool with an open update is moved forward (`Rebase`) when upstream moved past it; any
  other open proposal of the tool (an import, a re-draft) only keeps it from being opened twice.
- At most `limit` updates are open at once, oldest change first.
"""

from collections import defaultdict
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

from mendel_forge.proposals.proposal import OPEN, ModuleChange, State, Update
from mendel_forge.state import Held


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def tool_of(path: str) -> str:
    """`star/align` → `star`; a top-level module is its own tool."""
    return path.split("/", 1)[0]


class Upstream(_Frozen):
    path: str
    commit: str
    """The newest upstream commit that touched the module."""
    at: datetime


class Settings(_Frozen):
    cooldown: timedelta = timedelta(days=3)
    limit: int = 3
    ignored: frozenset[str] = frozenset()
    pinned: frozenset[str] = frozenset()


class OpenProposal(_Frozen):
    id: str
    tool: str
    state: State
    changes: tuple[ModuleChange, ...]


class Open(_Frozen):
    tool: str
    change: Update


class Rebase(_Frozen):
    proposal_id: str
    change: Update


def decide(held: list[Held], upstream: list[Upstream], settings: Settings,
           open_proposals: list[OpenProposal], now: datetime) -> list[Open | Rebase]:
    latest = {u.path: u for u in upstream}
    changed: dict[str, list[tuple[ModuleChange, datetime]]] = defaultdict(list)
    for module in held:
        found = latest.get(module.upstream_path)
        if found is None or found.commit == module.sha:
            continue
        changed[module.tool].append((ModuleChange(module=module.upstream_path, held=module.sha,
                                                  upstream=found.commit), found.at))
    busy = {p.tool for p in open_proposals if p.state in OPEN}
    # Only updates move forward and count against the limit (final review, issue 6): an open
    # import or re-draft of a tool keeps a second proposal from opening for it, nothing more.
    live = {p.tool: p for p in sorted(open_proposals, key=lambda p: p.id)
            if p.state in OPEN and p.changes}
    rebases: list[Rebase] = []
    candidates: list[tuple[datetime, str, Update]] = []
    for tool, found in sorted(changed.items()):
        if tool in settings.ignored or tool in settings.pinned:
            continue
        newest = max(at for _, at in found)
        if now - newest < settings.cooldown:
            continue
        change = Update(changes=tuple(sorted((c for c, _ in found), key=lambda c: c.module)))
        if tool in live:
            if live[tool].changes != change.changes:
                rebases.append(Rebase(proposal_id=live[tool].id, change=change))
            continue
        if tool in busy:
            continue
        candidates.append((newest, tool, change))
    room = max(settings.limit - len(live), 0)
    opened = [Open(tool=tool, change=change) for _, tool, change in sorted(candidates)[:room]]
    return [*rebases, *sorted(opened, key=lambda o: o.tool)]
