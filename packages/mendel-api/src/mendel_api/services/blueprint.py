"""The whole pipeline, resolved once, and revealed a step at a time. §1.4.

**Resolve the whole blueprint, reveal it incrementally.** Each *next step* is chosen with
downstream compatibility already known, so a session never makes a locally plausible choice that
dead-ends three steps later — and the browser knows where every node will finally sit before any
of them appears. Build still presents one step at a time; keeping the blueprint private in the
session is not the same as spawning it into the draft.

**Nothing here asks a model.** The resolver enumerated the modules, and tier 4 is resolved with
the flag: a person answers it in the walk (spec §13.1 of the consultant build). `ModelResolver`
stays in `authoring/resolver.py`, unwired, for a later Tier-4 answers fork.

**A choice's options are the resolver's, never a model's**: the producer decision's own
candidates, offered by the building stage (`stages/building.step_payload`, spec §13.6).

**This module holds no rows.** It turns a goal into a `Build`; `services.builds` stores it.
"""

from collections.abc import Sequence
from pathlib import Path

from comeni_core.artifact.build import Build
from comeni_core.artifact.pipeline import AiPoint, Pipeline
from comeni_core.plan.tiers import ValueSource
from mendel_compiler import layout, orchestrate
from mendel_resolver.goal import Goal
from mendel_resolver.ports import FlagOnlyResolver

from mendel_api.services import registry
from mendel_api.settings import registry_roots

__all__ = [
    "KEEP",
    "Build",
    "candidates",
    "registry_digest",
    "resolve",
]

KEEP = "keep"
"""The option id meaning *the step as the blueprint proposes it*.

Minted by the engine like every other option id, so accepting the default is posting an id
rather than posting nothing — a request with no option cannot be told apart from a request that
forgot one.
"""

def registry_digest(roots: Sequence[Path]) -> str:
    """One digest for a layer stack.

    A single layer is its own digest, so the common case stores the value every other part of
    the system already prints. A stack is a digest of its layers' digests in order — order
    matters, because the same two layers stacked the other way round are a different registry.
    """
    return registry.digest_of(list(roots))


def _after_measurers(order: list[str], pipeline) -> list[str]:
    """The layout's order, with each step's measurers brought forward to just before it (issue
    496).

    The layout ranks by edges, and a measured fact reaches a step through its input's meta, so
    STAR's index was offered before the genome-length measurement its `sa_index_nbases` reads.
    A measurer moves up, with the steps it is wired from; nothing else moves."""
    measured_at = {m.measurement: m.measured_at
                   for channel in pipeline.channels for m in channel.meta_at_run}
    position = {node: n for n, node in enumerate(order)}
    after: dict[str, set[str]] = {}
    for step in pipeline.steps:
        wired = {i.source.split(".", 1)[0] for i in step.inputs if i.source}
        measurers = {measured_at[f.measurement] for setting in step.settings if setting.at_run
                     for f in setting.at_run.facts if f.measurement in measured_at}
        after[step.id] = {n for n in wired | measurers if n in position and n != step.id}
    placed: list[str] = []

    def place(node: str, visiting: frozenset[str]) -> None:
        if node in placed or node in visiting:
            return
        for first in sorted(after.get(node, ()), key=position.__getitem__):
            place(first, visiting | {node})
        placed.append(node)

    for node in order:
        place(node, frozenset())
    return placed


def resolve(goal: Goal, *, roots: Sequence[Path] | None = None, ai=None) -> tuple[Build, list]:
    """Resolve `goal` once and fix the reveal order. **Tier 4 is resolved with the flag**: the
    questions stay open, visibly, for a person in the walk; nothing is guessed. The second value
    is the model calls made, always none now, kept so a later Tier-4 answers fork can return
    them for `ai_invocation`."""
    stack = list(roots or registry_roots())
    prepared = registry.prepared(stack)
    built = orchestrate.build(goal, registry_roots=stack, resolver=FlagOnlyResolver(), ai=ai,
                              prepared=prepared)
    # **Each step's declared ports, not only its wired ones** (plan 2 review): a step is drawn
    # as tall as its declared ports (#494), so its rank's next step must be placed below that.
    # The layers this build routed with: `registry.stack()`'s own when `roots` is the stack.
    routing = built.layers.routing
    declared = {}
    measuring = set()
    for step in built.pipeline.steps:
        contract = routing.get(step.module.contract_id)
        declared[step.id] = ([p.name for p in contract.consumes],
                             [p.name for p in contract.produces])
        if "measurement" in contract.roles:
            measuring.add(step.id)
    placed = layout.of(built.ir, ports=declared, hangs=measuring)
    order = _after_measurers(
        [node.id for node in sorted(placed.nodes, key=lambda n: (n.rank, n.order, n.id))],
        built.pipeline)
    blueprint = Build(
        # The digests the build pinned, combined: no second walk of the layers (#545).
        registry=registry.combine(list(prepared.digests)),
        order=order,
        placed={node.id: (node.x, node.y) for node in placed.nodes},
        pipeline=_used(built.pipeline),
        sites={node.id: node.site for node in built.ir.nodes if node.site is not None},
    )
    return blueprint, []


def _used(pipeline: Pipeline) -> Pipeline:
    """The pipeline saying which AI points it used: tier 4 when a model settled any of it, read
    from the pipeline, so the two cannot disagree."""
    settled = [w for step in pipeline.steps for w in (step.why, *(s.why for s in step.settings))]
    if AiPoint.TIER_4 in (pipeline.ai.available or []) and any(
            w.source is ValueSource.MODEL for w in settled):
        ai = pipeline.ai.model_copy(update={"used": [AiPoint.PROMPT, AiPoint.TIER_4]})
        return pipeline.model_copy(update={"ai": ai})
    return pipeline


def candidates(blueprint: Build, node_id: str) -> list[str]:
    """The router's own candidates at the site `node_id`'s tool was chosen at (§14.3 of the
    consultant build), in the registry's order. One that would cycle or fill an absent role
    shows up in `alternatives_of` as a refusal or as no change, never as a silent option."""

    site = blueprint.sites.get(node_id)
    if site is None:
        return []
    # **A contract that consumes the type it would stand in for is not an alternative** — the
    # router's own rule (a contract cannot satisfy its own input), applied by type. MultiQC
    # produces `qc.report` and consumes it; offered as FastQC's alternative, the "swap" quietly
    # built FastQC *and* MultiQC. Found twice before (the sorter for STAR, MultiQC for FastQC).
    return [
        c.id
        for c in registry.stack().registry.producers_of(site.type_id, site.states)
        if not _consumes(c, site.type_id)
    ]


def _consumes(contract, type_id: str) -> bool:
    """Whether any input of `contract` accepts `type_id`, under any of its alternatives."""
    return any(
        port.type_id == type_id
        or any(accepted.type_id == type_id for accepted in port.alternatives())
        for port in contract.consumes
    )
