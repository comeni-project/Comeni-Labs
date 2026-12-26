"""**Test fixtures only**: a goal and pipeline IR from a hand-drawn graph (audit 1, task 13).

A draft's pipeline is what the engine builds from its decisions; nothing in the app makes one from a
drawing any more. Compiler and resolver tests still draw small pipelines by hand to test emission
and resolution, and this is how those drawings become pipelines.

Unwired declared entry ports become what the goal has, while terminal outputs become what it
wants. Parameter settings use the same resolution ladder as ordinary builds. Drawn module choices
remain explicit tier-4 decisions unless supplied provenance records stronger evidence; the module
never infers that a drawn choice was structurally forced.
"""

from typing import NamedTuple

from comeni_core.artifact.materialise import _stem, _unique
from comeni_core.declared.contract import ModuleContract
from comeni_core.goal.asked import Goal, GoalInput
from comeni_core.plan.at_run import AtRunSource, MetaAtRun
from comeni_core.plan.decision import ParamDecision, ProducerDecision
from comeni_core.plan.draft import DraftGraph
from comeni_core.plan.ir import (
    InputRecord,
    IRChannel,
    IREdge,
    IRNode,
    PipelineIR,
    ResolvedValue,
)
from comeni_core.plan.tiers import Grain, Tier, ValueSource
from comeni_core.spell.marks import DecisionKey, Line, NodeId, SocketKey
from mendel_resolver import at_run
from mendel_resolver.layers import Layers
from mendel_resolver.ports import FlagOnlyResolver
from mendel_resolver.premises import build_premises
from mendel_resolver.resolve import (
    ParamContext,
    _layer_of,
    _name_the_measurers,
    _resolve_param,
)
from mendel_resolver.router import _optional_states, _strongest
from pydantic import BaseModel, ConfigDict, Field

__all__ = ["DraftProvenance", "Settled", "channels_of", "goal_of", "ir_of"]


class Settled(BaseModel):
    """Who settled one decision of a drawn fixture."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source: ValueSource
    tier: Tier
    reason: Line = ""
    axis_reason: Line = ""
    by: Line = ""
    """Model ID when `source` is `MODEL`; empty for other sources."""


class NodeSettled(BaseModel):
    """Independent provenance for a node's presence and selected contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    node: NodeId
    selection: Settled | None = None
    presence: Settled | None = None


class ParamSettled(BaseModel):
    """Provenance for one setting, keyed as `<node>.<param>`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    key: DecisionKey
    settled: Settled


class ChannelSettled(BaseModel):
    """Provenance for a grain override, keyed by its stable input sockets."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ports: tuple[SocketKey, ...]
    settled: Settled


class DraftProvenance(BaseModel):
    """Server-owned provenance sidecar for draft nodes, parameters, and channels.

    The browser-writable `DraftGraph` does not accept these trusted fields. Typed record lists
    provide validated keys and deterministic ordering; empty lists mean no provenance is recorded.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    nodes: list[NodeSettled] = Field(default_factory=list)
    params: list[ParamSettled] = Field(default_factory=list)
    channels: list[ChannelSettled] = Field(default_factory=list)

    def node(self, node_id: str) -> NodeSettled | None:
        return next((n for n in self.nodes if n.node == node_id), None)

    def param(self, key: str) -> Settled | None:
        return next((p.settled for p in self.params if p.key == key), None)

    def channel(self, ports: tuple[str, ...]) -> Settled | None:
        return next((c.settled for c in self.channels if tuple(c.ports) == tuple(ports)), None)

    def retaining(
        self, *, nodes: set[str], params: set[str], channels: set[tuple[str, ...]]
    ) -> "DraftProvenance":
        """Return a sidecar containing only subjects that remain in the edited graph."""
        return DraftProvenance(
            nodes=[n for n in self.nodes if n.node in nodes],
            params=[p for p in self.params if p.key in params],
            channels=[c for c in self.channels if tuple(c.ports) in channels],
        )



def _contracts(graph: DraftGraph, layers: Layers) -> dict[str, ModuleContract]:
    """Every node's contract. Raises rather than reports — `validate` is what reports, and
    materialising an invalid graph is a caller error rather than a user one."""
    # The routing registry: a drawn graph may hold generated measuring steps (#465).
    return {n.id: layers.routing.get(n.contract_id) for n in graph.nodes}


def goal_of(graph: DraftGraph, layers: Layers) -> Goal:
    """What this drawing is for, read off the drawing.

    `want` is what nothing downstream consumes — a terminal output. `have` is every input the
    graph does not wire, whose type declares an `entry_channel`, because that is precisely what
    arrives from `params` rather than from a step.
    """
    contracts = _contracts(graph, layers)
    wired_out = {(e.from_node, e.from_port) for e in graph.edges}

    want: list[str] = []
    for node in graph.nodes:
        for port in contracts[node.id].produces:
            if (node.id, port.name) not in wired_out and port.type_id not in want:
                want.append(port.type_id)

    # ═══ ONE INPUT PER CHANNEL, NOT PER TYPE — spec §3 ════════════════════════════════════
    #
    # This deduplicated by `type_id` in one line —
    #
    #     if all(i.type_id != alternative.type_id for i in have):
    #
    # — and that line was the whole of why the spine's three `annotation.gtf` consumers were a
    # single hole nobody could address. A goal can say *I have two annotations* now.
    have = [
        GoalInput(type_id=channel.type_id, name=channel.name)
        for channel in channels_of(graph, layers)
    ]

    # Sorted by `(type_id, name)`: a `Goal` reaches `pipeline.yml`, and byte-identical output is
    # a hard requirement (invariant 10). It sorted by `type_id` alone, which stopped being a
    # total order the moment two inputs could share one.
    return Goal(
        have=sorted(have, key=lambda i: (i.type_id, i.name)),
        want=sorted(want),
        profile=graph.profile,
    )


_GRAIN_AXIS = (
    "how many times this channel delivers is a judgement about the experiment: one "
    "reference for the whole study, or one per sample"
)


def _grain_choice(drawn, source: ValueSource, chose: Settled | None = None) -> ResolvedValue:
    """Why a channel's grain is not its type's.

    **Tier 4, and invariant 6 is why.** Whether two GTF ports are fed by one file or by two is
    not derivable from the drawing — both are legal pipelines and they analyse different
    experiments — so a person decided, and a person's decision is flagged however confident they
    were. Same tier `_param_why` stamps for a value somebody typed, and for the same reason.

    **The reason is theirs, empty included.** Boilerplate here would replace what somebody wrote
    with what the resolver would have said, which is A77 exactly: `upgrade` overwrote a
    reviewer's own words with *"selected the first of 1 candidates without judgement"*.
    """
    if chose is not None:
        return ResolvedValue(
            value=drawn.grain,
            tier=chose.tier,
            source=chose.source,
            reason=chose.reason,
            axis_reason=chose.axis_reason or _GRAIN_AXIS,
        )
    return ResolvedValue(
        value=drawn.grain,
        tier=Tier.AMBIGUOUS,
        source=source,
        reason=drawn.why or "no reason was given for this channel's grain",
        axis_reason=_GRAIN_AXIS,
    )


class DrawnChannel(NamedTuple):
    """One channel a drawing implies: its name, its type, and the sockets it feeds."""

    name: str
    type_id: str
    ports: tuple[str, ...]
    grain: Grain | None = None
    """What the drawing said this channel's grain is, or `None` for the type's default."""
    why: str = ""
    """The person's reason for that override."""


def channels_of(graph: DraftGraph, layers: Layers) -> list[DrawnChannel]:
    """Every channel this drawing reads from outside, named.

    ═══ THE GROUPING IS THE PERSON'S; THE ORDER AND THE NAMES ARE THE SHAPE'S ═══════════════

    `DraftChannel` says which sockets share a channel — a decision only a person can make,
    because one GTF feeding two steps and two GTFs feeding one each are both legal pipelines
    that analyse different experiments. Everything unlisted keeps the default, **one channel per
    type**, which is what every drawing meant before this existed.

    ═══ ORDERED ON SHAPE, NEVER ON IDENTITY — spec §11.2 ════════════════════════════════════

    `useGraph.nextId` mints `star_align_1`, `star_align_2` … from the ids currently *taken*, so
    adding two STAR nodes and deleting the first leaves `star_align_2` where drawing one fresh
    gives `star_align_1`. **Two structurally identical graphs, two different node ids** — and an
    order keyed on them would make a person's `params.*` depend on the order they clicked.

    So a channel sorts on `(depth of its shallowest consumer, that consumer's contract, the port
    name)`. Depth is computed from the edges here rather than taken from `dag_core.layout`:
    the arithmetic is six lines, and the alternative is a dependency from `mendel-resolver` onto
    a layout package for one integer.

    **Two isomorphic consumers tie**, and the tie is broken by type id and then by the sorted
    port keys — which does read a node id, and is the one place it can. Two graphs that differ
    only by which of two *interchangeable* nodes came first are isomorphic: whichever way the
    tie falls, the emitted workflow describes the same computation. That is a weaker claim than
    the rest of this function makes and it is written down rather than buried.
    """
    contracts = _contracts(graph, layers)
    wired_in = {(e.to_node, e.to_port) for e in graph.edges}
    depth = _depths(graph)

    # Every socket fed from outside, with the type it reads.
    sockets: list[tuple[str, str]] = []
    for node in graph.nodes:
        for port in contracts[node.id].consumes:
            if (node.id, port.name) in wired_in:
                continue
            for alternative in port.alternatives():
                if alternative.type_id in layers.vocabulary.entry_channels:
                    sockets.append((f"{node.id}.{port.name}", alternative.type_id))
                    break

    declared = {key: n for n, channel in enumerate(graph.channels) for key in channel.ports}
    # A drawn channel may also say what scope it is, which is a judgement about an experiment
    # rather than a fact about the type — see `DraftChannel.grain`.
    said = {n: channel for n, channel in enumerate(graph.channels)}
    groups: dict[tuple, list[str]] = {}
    types: dict[tuple, str] = {}
    for key, type_id in sockets:
        # A socket a person has grouped keys on that group; everything else keys on its type,
        # which is the one-channel-per-type default.
        group = ("drawn", declared[key]) if key in declared else ("type", type_id)
        groups.setdefault(group, []).append(key)
        types[group] = type_id

    def rank(group: tuple) -> tuple:
        ports = sorted(groups[group])
        shallowest = min(
            (depth[k.split(".", 1)[0]], contracts[k.split(".", 1)[0]].id, k.split(".", 1)[1])
            for k in ports
        )
        return (*shallowest, types[group], tuple(ports))

    taken: dict[str, None] = {}
    return [
        DrawnChannel(
            name=_unique(_stem(types[group]), taken),
            type_id=types[group],
            ports=tuple(sorted(groups[group])),
            grain=said[group[1]].grain if group[0] == "drawn" else None,
            why=said[group[1]].why if group[0] == "drawn" else "",
        )
        for group in sorted(groups, key=rank)
    ]


def _drawn_inputs(graph: DraftGraph, contracts: dict[str, ModuleContract],
                  goal: Goal, grains=None) -> dict[str, list[InputRecord]]:
    """Each drawn step's optional inputs, decided as the router decides them (issue 496).

    Off unless something turns one on: the person's switch in the goal, a constraint row, an
    output the drawing uses that is written only with it, or the drawing itself, where an edge
    feeds the port or another step requires the same file from outside, so every run supplies
    it. With no record the emitter took every optional input as on, and an unwired one became a
    `params.*` file the run demanded."""
    required_outside = {
        port.type_id: contract.id
        for node_id, contract in sorted(contracts.items())
        for port in contract.consumes
        if port.required and port.type_id
        and not any(e.to_node == node_id and e.to_port == port.name for e in graph.edges)
    }
    found: dict[str, list[InputRecord]] = {}
    for node in graph.nodes:
        contract = contracts[node.id]
        optional = {p.name: p for p in contract.consumes if not p.required}
        if not optional:
            continue
        into = [e for e in graph.edges if e.to_node == node.id]
        types = {}
        for edge in into:
            made = next((o for o in contracts[edge.from_node].produces
                         if o.name == edge.from_port), None)
            if made is not None:
                types[edge.to_port] = made.type_id
        on = {e.to_port: f"{e.from_node} feeds it in this pipeline" for e in into
              if e.to_port in optional}
        for name, port in optional.items():
            if name not in on and port.type_id in required_outside and \
                    required_outside[port.type_id] != contract.id:
                on[name] = f"{required_outside[port.type_id]} reads the same file in every run"
        used = {e.from_port for e in graph.edges if e.from_node == node.id}
        needed = [o for o in contract.produces if o.name in used] or [None]
        records: list[InputRecord] = []
        for output in needed:
            records = _strongest(records, _optional_states(goal, contract, output, types, on,
                                                           grains=grains))
        found[node.id] = records
    return found


def _depths(graph: DraftGraph) -> dict[str, int]:
    """How far along the flow each node sits — longest path from a root.

    Six lines rather than a dependency on `dag_core.layout`, which computes the same integer as
    part of placing boxes on a screen. Cycles are `validate`'s to report (`MD0503`); this stops
    rather than looping, so a cyclic draft gets a bad order rather than a hang.
    """
    into: dict[str, list[str]] = {node.id: [] for node in graph.nodes}
    for edge in graph.edges:
        if edge.to_node in into:
            into[edge.to_node].append(edge.from_node)
    depth: dict[str, int] = {}

    def of(node: str, seen: frozenset[str]) -> int:
        if node in depth:
            return depth[node]
        if node in seen:
            return 0
        got = max((of(p, seen | {node}) + 1 for p in into.get(node, [])), default=0)
        depth[node] = got
        return got

    for node in graph.nodes:
        of(node.id, frozenset())
    return depth


def _override(value: object, chose: Settled | None, drawn_by_model: bool, by: str) -> dict:
    """Which override field records this decision, and whether one is recorded at all.

    **A resolver-settled choice carries neither**, and that is the half worth stating. MD0220
    refuses a value claiming `source: human` that no person actually answered; the mirror of it
    is a value the resolver settled being *given* a human override because the builder stamps one
    on everything. The artifact would then say a person cleared a review nobody looked at.

    Without a recorded decision this falls back to the whole-draft `by`, which is what every
    manual-builder draft still relies on.
    """
    if chose is None:
        return (
            {"model_override": value, "model_override_by": by}
            if drawn_by_model
            else {"human_override": value}
        )
    if chose.source is ValueSource.MODEL:
        return {"model_override": value, "model_override_by": chose.by or by}
    if chose.source is ValueSource.HUMAN:
        return {"human_override": value}
    return {}


def ir_of(
    graph: DraftGraph,
    layers: Layers,
    *,
    by: str = "",
    provenance: DraftProvenance | None = None,
    goal: Goal | None = None,
) -> PipelineIR:
    """The drawing as an IR, with every choice recorded as somebody's.

    `by` names a model when one drew the **whole** graph. Empty means a person did, and the two
    land in different fields — `model_override` versus `human_override` — because a pipeline an
    agent assembled must not be indistinguishable from one a person drew by hand.

    `provenance` is §1.8's per-decision record, and it is what makes a *mixed* session tellable.
    The whole-draft `by` can only say one thing about a graph, so a Spawn pipeline that somebody
    later edits in one place becomes, in the artifact, a pipeline a person drew: the resolver's
    reasons are overwritten and its tiers become 4. That inverts the artifact's own claim — it
    would say a human decided things no human ever saw.

    **`None` is today's behaviour, byte for byte**, and `test_no_sidecar_is_byte_for_byte_what_it
    _always_was` holds it. The manual builder is shipped and none of its drafts has a sidecar; if
    an absent one changed a single reason string, every existing draft would emit differently the
    next time somebody opened it.

    An entry naming a node the graph no longer has is **ignored** rather than refused: this walks
    the graph, so a stale entry has nothing to attach to. The service drops them on edit; this is
    the belt.
    """
    settled = provenance or DraftProvenance()
    contracts = _contracts(graph, layers)
    # `goal`: the confirmed goal of a conversation's draft, when there is one. What it says
    # differs between samples decides which settings are looked up per sample in the run
    # (final review, Critical); the rest is derived from the drawing, as always.
    stated = goal
    goal = goal_of(graph, layers)
    if stated is not None and stated.constraints.varies:
        goal = goal.model_copy(update={"constraints": goal.constraints.model_copy(
            update={"varies": list(stated.constraints.varies)})})
    resolver = FlagOnlyResolver()
    # Built once and threaded, exactly as `resolve()` does it: a premise set is a function of
    # the goal and the derivations, so building it twice is two chances to build it differently.
    premises = build_premises(
        goal=goal, derivations=layers.rules.derivations, measurements=layers.measurements
    )
    drawn_by_model = bool(by)
    source = ValueSource.MODEL if drawn_by_model else ValueSource.HUMAN
    who = "drawn by a model" if drawn_by_model else "drawn by a person"

    decisions: list = []

    def _recorded(entry: Settled | None, value: object, fallback: ResolvedValue) -> ResolvedValue:
        """A recorded decision, or the drawn-by-hand fallback when nothing recorded one.

        The fallback is built by the caller rather than here, so that the no-sidecar path
        constructs exactly the object it always did — the byte-for-byte promise is easier to keep
        than to check, and this is where it would be lost.
        """
        if entry is None:
            return fallback
        return ResolvedValue(
            value=value,
            tier=entry.tier,
            source=entry.source,
            reason=entry.reason,
            axis_reason=entry.axis_reason,
        )

    drawn_inputs = _drawn_inputs(graph, contracts, stated if stated is not None else goal,
                                 layers.vocabulary.grains)
    nodes = []
    for node in graph.nodes:
        recorded = settled.node(node.id)
        nodes.append(
            IRNode(
                id=node.id,
                contract_id=node.contract_id,
                # **Empty, and filled below.** A `DraftParam` is not a `ParamBinding`: it carries
                # the answer and the reason, and the tier is this module's to stamp rather than
                # the client's to claim.
                params=[],
                selection=_recorded(
                    recorded.selection if recorded else None,
                    node.contract_id,
                    ResolvedValue(
                        value=node.contract_id,
                        tier=Tier.AMBIGUOUS,
                        source=source,
                        reason=f"{who} in the builder rather than resolved from a goal",
                        axis_reason="which contract fills this step",
                    ),
                ),
                presence=_recorded(
                    recorded.presence if recorded else None,
                    None,
                    ResolvedValue(
                        value=None,
                        tier=Tier.AMBIGUOUS,
                        source=source,
                        reason=f"this step exists because it was {who}",
                        axis_reason="whether this step exists at all",
                    ),
                ),
                inputs=drawn_inputs.get(node.id, []),
            )
        )

    # Settings, through the same ladder `resolve()` uses. A param the person already set in the
    # builder wins — it is on the `DraftNode` — and everything else is decided here.
    for ir_node, drawn in zip(nodes, graph.nodes, strict=True):
        contract = contracts[drawn.id]
        typed = {p.name: p for p in drawn.params}
        for param in contract.params:
            answer = typed.get(param.name)
            if answer is not None:
                key = f"{drawn.id}.{param.name}"
                chose = settled.param(key)
                # **The server stamps the tier, not the client.** A browser claiming tier 1 on
                # a value somebody typed would put a lie in `pipeline.yml` that nothing
                # downstream could catch. Tier 4 because a person who typed a value had a
                # choice and made it, and invariant 6 says that is flagged even when they were
                # certain.
                ir_node.set_param(
                    param.name,
                    ResolvedValue(
                        value=answer.value,
                        tier=chose.tier if chose else Tier.AMBIGUOUS,
                        source=chose.source if chose else source,
                        reason=(
                            chose.reason
                            if chose
                            else answer.why or f"set in the builder, {who}, with no reason given"
                        ),
                        axis_reason=(
                            chose.axis_reason
                            if chose and chose.axis_reason
                            else param.because or f"{param.name} is a declared setting"
                        ),
                    ),
                )
                override = _override(answer.value, chose, drawn_by_model, by)
                decisions.append(
                    ParamDecision(
                        # **`<node>.<param>` with no prefix.** `Pipeline`'s MD0220 check looks
                        # a param decision up by exactly this key to confirm that a value
                        # claiming `source: human` is backed by a person actually answering it.
                        # A prefixed key is a decision the artifact cannot find, and the value
                        # is then a review cleared by assertion — which is what MD0220 exists
                        # to refuse. It refused this, correctly, the first time it ran.
                        key=key,
                        subject=key,
                        reason=chose.reason if chose else f"set in the builder, {who}",
                        resolved_by="builder",
                        tier=chose.tier if chose else Tier.AMBIGUOUS,
                        chosen=answer.value,
                        override_reason=answer.why,
                        **override,
                    )
                )
                continue
            value, decision = _resolve_param(
                param,
                ParamContext(
                    node_id=ir_node.id,
                    roles=tuple(contract.roles),
                    implementation=contract.id,
                    from_layer=_layer_of(layers.registry, contract.id),
                    goal=goal,
                    rules=layers.rules,
                    premises=premises,
                    resolver=resolver,
                    backed={},
                ),
            )
            ir_node.set_param(param.name, value)
            if decision is not None:
                decisions.append(decision)

    edges = []
    for edge in graph.edges:
        port = next(p for p in contracts[edge.from_node].produces if p.name == edge.from_port)
        edges.append(
            IREdge(
                from_node=edge.from_node,
                from_port=edge.from_port,
                to_node=edge.to_node,
                to_port=edge.to_port,
                # Read off the PRODUCING port, which is the only honest source: a drawn edge
                # states four names and knows nothing about types.
                type_id=port.type_id,
                states=port.state,
            )
        )

    for node in graph.nodes:
        recorded = settled.node(node.id)
        chose = recorded.selection if recorded else None
        decisions.append(
            ProducerDecision(
                key=f"producer:{node.id}",
                subject=node.id,
                reason=chose.reason if chose else f"{who} in the builder",
                resolved_by="builder",
                tier=chose.tier if chose else Tier.AMBIGUOUS,
                candidates=[node.contract_id],
                chosen=node.contract_id,
                **_override(node.contract_id, chose, drawn_by_model, by),
            )
        )

    ir = PipelineIR(
        # **The wiring the drawing decided**, so materialisation does not have to re-derive it
        # and cannot derive it differently. Empty for a goal-driven build, which is one channel
        # per type and needs no map.
        channels=[
            IRChannel(
                name=c.name,
                type_id=c.type_id,
                ports=sorted(c.ports),
                grain=_grain_choice(c, source, settled.channel(tuple(sorted(c.ports))))
                if c.grain
                else None,
            )
            for c in channels_of(graph, layers)
        ],
        nodes=nodes,
        edges=edges,
        decisions=decisions,
        profile=graph.profile,
        registry_layers=[p.name for p in layers.paths],
    )
    _decided_in_the_run(ir, graph, contracts, layers, goal, premises, resolver)
    return ir


def _decided_in_the_run(ir: PipelineIR, graph: DraftGraph, contracts: dict, layers: Layers,
                        goal: Goal, premises: dict, resolver) -> None:
    """The settings of a drawn graph decided at run time (#217, #466), as `resolve` decides
    them: a rule waiting on facts each of which the graph's own measuring step measures or the
    samplesheet carries. The drawing holds the
    steps; this records the lookup and the join. A setting a person answered stays theirs, and
    a graph without the measuring step keeps the setting as it was resolved."""
    answered = frozenset(f"{n.id}.{p.name}" for n in graph.nodes for p in n.params)
    needs = at_run.needed(ir, layers.routing, layers.rules, premises, layers.measurements, goal,
                          answered)
    measuring = {}
    for need in needs:
        for fact in need.facts:
            node = next((n for n in ir.nodes if f"measurement.{fact}" in
                         {p.type_id for p in contracts[n.id].produces}), None)
            if node is not None:
                measuring[fact] = node

    def met(need) -> bool:
        """Every fact a step measures has that step in the drawing; a cell needs none."""
        return all(f in measuring for f in need.facts
                   if need.source(f) is not AtRunSource.CELL)

    by_id = {n.id: n for n in ir.nodes}
    for need in (n for n in needs if met(n)):
        node, contract = by_id[need.node_id], contracts[need.node_id]
        param = next(p for p in contract.params if p.name == need.param)
        value, decision = _resolve_param(param, ParamContext(
            node_id=node.id, roles=tuple(contract.roles), implementation=contract.id,
            from_layer=_layer_of(layers.registry, contract.id), goal=goal, rules=layers.rules,
            premises=premises, resolver=resolver, backed={},
            measurements=layers.measurements, at_run={need.param: need}))
        if value.at_run is not None:
            # In place: the setting was resolved once already, without the lookup, and its
            # question then recorded is no longer one (final review).
            for binding in node.params:
                if binding.name == need.param:
                    binding.value = value
            key = f"{node.id}.{need.param}"
            ir.decisions = [d for d in ir.decisions if d.key != key]
            if decision is not None:
                ir.decisions.append(decision)
    _name_the_measurers(ir, {fact: node.contract_id for fact, node in measuring.items()})
    read = {f.measurement for node in ir.nodes for b in node.params
            if b.value.at_run is not None for f in b.value.at_run.facts
            if f.source is not AtRunSource.CELL}
    facts = sorted(f for f in read if f in measuring)
    ir.meta_at_run = [
        MetaAtRun(measurement=fact, meta_key=fact,
                  type_id=layers.measurements.get(fact).describes,
                  measured_at=measuring[fact].id, measured_port=fact)
        for fact in facts
    ]
