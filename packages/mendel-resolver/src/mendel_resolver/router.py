"""Build a route backward from requested outputs to available inputs.

The router inserts producers until every input is reachable. It rejects cycles, bounded-depth
overruns, and person-authored constraints that cannot be honoured. Candidate selection is
deterministic: unique structural fits are tier 1, registry priority is tier 2, matching rules are
tier 3, and unresolved ties are tier 4 decisions for review.
"""

from collections.abc import Callable, Mapping
from typing import NamedTuple

from comeni_core.declared.constraints import rows_of, sentence
from comeni_core.declared.contract import InputPort, ModuleContract
from comeni_core.declared.registry import Registry
from comeni_core.diagnostics import coded
from comeni_core.goal.asked import InputState, ProducerPin, Site, SourcePin
from comeni_core.goal.premise import PremiseRecord
from comeni_core.logic.condition import When
from comeni_core.plan.decision import DecisionRecord, ProducerAsked, ProducerDecision
from comeni_core.plan.ir import InputDecider, InputRecord, Tier
from comeni_core.plan.tiers import ValueSource
from comeni_core.review import Excerpt
from pydantic import BaseModel, Field

from mendel_resolver.goal import Goal
from mendel_resolver.ports import AmbiguityResolver, FlagOnlyResolver
from mendel_resolver.rules import Pin, RuleTable


class UnroutableError(ValueError):
    """Raised when no chain of contracts can reach a wanted type.

    `missing` names the type and states nothing produces, where one is known — so a caller can
    say *this goal needs `genome.fasta`* without parsing a message meant for a person.
    """

    def __init__(self, message: str, *, missing: tuple[str, frozenset[str]] | None = None):
        super().__init__(message)
        self.missing = missing


class ConstraintViolation(UnroutableError):
    """Raised when a tool's constraints (#460) cannot hold in this pipeline: an input a person
    switched off is needed (MD0609), a needed output's condition fails (MD0608), or a
    connection or setting is forbidden (MD0610)."""


class UnroutablePinError(UnroutableError):
    """Raised when a rule pins a contract whose own inputs cannot be reached.

    A pinned candidate is authoritative; the router does not silently fall back to another
    candidate when that candidate's inputs cannot be reached.
    """


class IntentConflict(UnroutableError):
    """Raised when a person's role, exclusion, or source constraint cannot be honoured.

    ``intent`` retains the conflicting constraint so callers can identify it without parsing the
    human-readable error message.
    """

    def __init__(self, message: str, *, intent: object):
        super().__init__(message)
        self.intent = intent


class RouteStep(BaseModel):
    """One selected producer and the evidence for its presence and implementation."""
    contract_id: str
    node_id: str
    satisfies: str
    site: Site
    """Where this step's tool was chosen: `satisfies` with the states asked of it there. A
    person's pin names a site, and the authoring blueprint offers a step's alternatives from it."""
    selection_tier: Tier = Tier.STRUCTURAL
    selection_reason: str = "the only contract that produces this"

    presence_tier: Tier = Tier.STRUCTURAL
    presence_reason: str = ""
    """Why the step exists, independently of why this contract was selected for it."""
    selection_premise: list[PremiseRecord] = Field(default_factory=list)
    """The facts read by the selection rule, carried to ``IRNode.selection``."""

    selection_axis_reason: str = ""
    """Why this *kind* of decision is made this way, where `selection_reason` is why this
    contract won. A rule block's citation justifies the axis and was being printed as the
    row's reason. A79, A107."""
    selection_source: ValueSource = ValueSource.RESOLVER
    """Who settled it. `HUMAN` when a replayed record carried a `human_override`.

    Defaulted, unlike `from_layer` below: every branch of `_choose` answers it explicitly,
    and the honest default for a step nobody overrode is the one the resolver made."""
    from_layer: str | None
    """Which layer this selection came from. **No default.**

    A22: `_choose` could resolve a contract by an overlay's *rule* and then build the step
    from `registry.layer_of`, which names the layer the contract was found in — so the
    artifact asserted the base layer had decided. The fix that lasts is not remembering to
    read the pin: it is that a `RouteStep` cannot be constructed without answering this.
    `None` is still a legal answer (a single-layer build), but it has to be given."""

    displaced_layer: str | None = None
    """Which lower layer this beat, if any. Audit A5, A15, A22."""

    inputs: list[InputRecord] = Field(default_factory=list)
    """Each optional input's state and why, sorted by port (#460)."""


class RoutePlan(BaseModel):
    steps: list[RouteStep] = Field(default_factory=list)
    decisions: list[DecisionRecord] = Field(default_factory=list)
    """Ambiguities met while routing, already resolved and recorded.

    Records rather than bare `Ambiguity`s, because the resolver is now asked *here* — at
    the point the choice is made and can still affect it. It used to be asked afterwards,
    in `resolve()`, once `ir.nodes` and `ir.edges` were built, so its answer could only be
    written down. A record made anywhere but where the decision is taken can disagree with
    the decision. Audit 2026-08-06, A8.
    """


def _node_id(contract: ModuleContract) -> str:
    return contract.nf_process.lower()


def _have_satisfies(goal: Goal, type_id: str, states: frozenset[str]) -> bool:
    return any(held.type_id == type_id and states <= held.states for held in goal.have)


def _kinds_reaching(registry: Registry, goal: Goal, port: InputPort,
                    visiting: frozenset[str]) -> list[frozenset[str]]:
    """The producers of `port`'s first alternative, grouped by the analysis inputs each is
    reached from through required inputs, in the order the analysis has them (#435).

    Static reachability over the registry, nothing routed: a producer whose inputs nothing in
    the analysis leads to is in no group. Two producers reached from the same inputs compete
    as they always have."""
    order = {held.type_id: n for n, held in enumerate(goal.have)}
    memo: dict[str, frozenset[str]] = {}

    def reaches(contract: ModuleContract, seen: frozenset[str]) -> frozenset[str]:
        if contract.id in memo:
            return memo[contract.id]
        found: set[str] = set()
        for consumed in contract.consumes:
            if not consumed.required:
                continue
            for alternative in consumed.alternatives():
                if _have_satisfies(goal, alternative.type_id, alternative.states):
                    found.add(alternative.type_id)
                    continue
                for upstream in registry.producers_of(alternative.type_id, alternative.states):
                    if upstream.id not in seen:
                        found |= reaches(upstream, seen | {upstream.id})
        memo[contract.id] = frozenset(found)
        return memo[contract.id]

    first = port.alternatives()[0]
    groups: dict[frozenset[str], set[str]] = {}
    for producer in registry.producers_of(first.type_id, first.states):
        if producer.id in visiting:
            continue
        kinds = reaches(producer, visiting | {producer.id})
        if kinds:
            groups.setdefault(kinds, set()).add(producer.id)
    return [frozenset(groups[k]) for k in sorted(
        groups, key=lambda k: (min(order[t] for t in k), sorted(k)))]


def _surplus(contract: ModuleContract, type_id: str, states: frozenset[str]) -> int:
    """How many states this producer adds beyond what was asked for.

    `producers_of` matches on superset, which is the right semantics for a
    requirement: asking for `coordinate_sorted` should accept a producer that also
    indexes. But when nothing is required, every producer of the type matches, and
    the aligner and the sorter become indistinguishable. Preferring the smallest
    surplus means "get me a BAM" gets an aligner rather than an aligner plus a sort
    nobody asked for.
    """
    return min(
        len(port.state - states)
        for port in contract.produces
        if port.type_id == type_id and states <= port.state
    )


def _layer_name(registry: Registry, contract_id: str) -> str | None:
    """The name of the layer a contract came from, for a record a human reads."""
    at = registry.layer_of.get(contract_id)
    if at is None or at >= len(registry.layer_order):
        return None
    return registry.layer_order[at]


def _displaced_layer(
    registry: Registry, chosen: ModuleContract, candidates: list[ModuleContract]
) -> str | None:
    """The lowest layer that offered a candidate this winner beat, if any.

    **Displacement, not origin.** A layer supplying a module no lower layer had is a lab
    using the system as designed, and reporting it would put a notice beside every module
    an overlay contributes — burying the one that rerouted the pipeline. Invariant 11 is
    about an overlay *changing* what the base registry would have done.

    Reads `candidates` after the cycle filter, so a contract excluded from contention did
    not lose to anything and is not counted as displaced.
    """
    order = registry.layer_order
    winner_at = registry.layer_of.get(chosen.id)
    if winner_at is None or winner_at >= len(order):
        return None

    # Indexes throughout. This compared *names* — `order.index(layer_of[id])` — so two
    # layers sharing a name resolved to the lower one's position and a real reroute went
    # unreported. A25: identity is position.
    beaten = [
        at
        for candidate in candidates
        if candidate.id != chosen.id
        and (at := registry.layer_of.get(candidate.id)) is not None
        and at < winner_at
    ]
    return order[min(beaten)] if beaten else None


def route(
    goal: Goal,
    registry: Registry,
    rules: RuleTable | None = None,
    resolver: AmbiguityResolver | None = None,
    max_depth: int = 10,
    *,
    premises: dict[str, object] | None = None,
    absent_roles: frozenset[str] = frozenset(),
    branch: Mapping[str, str] | None = None,
    grains: Mapping[str, object] | None = None,
) -> RoutePlan:
    """A rule table needs the premises it will be matched against, and says so.

    `premises or {}` would be the obvious spelling and is the wrong one: an empty premise
    set makes every `when` fail, so a caller that forgot the argument would get a rule table
    that silently stops firing rather than an error. That is A122's shape — a rule that
    validates and never applies — arriving through a default. Building them here instead is
    not an option: `build_premises` needs the measurement registry, and threading that into
    the router to serve one default would put a second construction site on the one thing
    `same goal in -> same pipeline out` rests on.
    """
    plan = RoutePlan()
    resolver = resolver or FlagOnlyResolver()
    if rules is not None and premises is None:
        raise ValueError(
            "route() was given a rule table and no premises, so every `when` would fail "
            "and the table would appear to hold no matching row. Build them once with "
            "`build_premises(goal=..., derivations=rules.derivations, measurements=...)` "
            "and pass them in — `resolve()` is the caller that does."
        )
    premises = premises if premises is not None else {}
    emitted: set[str] = set()
    # Each step's optional-input states across every visit: a later need may raise one an
    # earlier visit left off (final review I2), so the order of the wants cannot decide it.
    seen_inputs: dict[str, list[InputRecord]] = {}

    def checkpoint() -> Callable[[], None]:
        """The plan as it is now, and how to return to it."""
        steps, decisions = len(plan.steps), len(plan.decisions)
        done, seen = set(emitted), {k: list(v) for k, v in seen_inputs.items()}
        # A revisit rewrites an earlier step's inputs in place, so those are kept too.
        inputs = [list(step.inputs) for step in plan.steps]

        def restore() -> None:
            for step, kept in zip(plan.steps, inputs, strict=False):
                step.inputs = kept
            del plan.steps[steps:]
            del plan.decisions[decisions:]
            emitted.clear()
            emitted.update(done)
            seen_inputs.clear()
            seen_inputs.update(seen)
        return restore

    def satisfy(
        type_id: str,
        states: frozenset[str],
        depth: int,
        visiting: frozenset[str],
        because: str = "",
        only: str | None = None,
        among: frozenset[str] | None = None,
    ) -> None:
        if depth > max_depth:
            raise UnroutableError(f"exceeded depth {max_depth} satisfying {type_id}")
        if _have_satisfies(goal, type_id, states):
            return

        # A contract cannot satisfy its own input. SAMTOOLS_SORT consumes alignment.bam
        # and produces alignment.bam; without this it selects itself forever.
        # A `presence: absent` decision removes every contract filling that role, which is
        # why the decision targets a role rather than a contract: a laboratory that adds a
        # second trimmer does not have to name it in the rule that turns trimming off.
        candidates = [
            c
            for c in registry.producers_of(type_id, states)
            if c.id not in visiting and not (absent_roles & set(c.roles))
            and (only is None or c.id == only) and (among is None or c.id in among)
        ]
        # **A tool a person excluded here is not a candidate** (A1). When it was the only one,
        # the exclusion is named rather than reported as a type nothing makes.
        site = Site(type_id=type_id, states=states)
        excluded = goal.constraints.excluded_at(site)
        kept = [c for c in candidates if c.id not in excluded]
        if candidates and not kept:
            gone = next(e for e in goal.constraints.exclusions
                        if e.site == site and e.contract in {c.id for c in candidates})
            raise IntentConflict(
                coded("MD0320", f"you excluded {gone.contract} where {type_id} is made, and "
                      "nothing else can make it here. Allow it again, or choose another tool "
                      "for this step — `mendel explain MD0320`."),
                intent=gone,
            )
        dropped = sorted(c.id for c in candidates if c.id in excluded)
        candidates = kept
        if not candidates:
            raise UnroutableError(
                f"nothing produces {type_id} with states {sorted(states)}",
                missing=(type_id, frozenset(states)),
            )

        choice = _choose(type_id, states, candidates, goal, rules, resolver, plan, premises,
                         branch or {})
        if dropped:
            choice = choice._replace(
                reason=f"you excluded {', '.join(dropped)} here; {choice.reason}"
            )
        chosen, pin = choice.contract, choice.pin

        # The required inputs first, so the types they were connected with are known when the
        # optional ones are decided: a row on `type.<input>` can need one (#464).
        types: dict[str, str] = {}

        def route_port(port: InputPort) -> None:
            source = goal.constraints.source_at(chosen.id, port.name)
            if source is not None:
                # Two of the person's own choices disagree: named before routing, not wrapped.
                _not_ruled_out(goal, registry, source, _feeding(registry, port, source),
                               absent_roles)
            try:
                if source is not None:
                    # **A person chose what feeds this port** (A1): route through that tool.
                    made = _feeding(registry, port, source)
                    satisfy(made.type_id, frozenset(made.state), depth + 1,
                            visiting | {chosen.id},
                            because=f"you chose {source.producer} to feed {chosen.id}'s "
                                    f"{port.name}",
                            only=source.producer)
                    types[port.name] = made.type_id
                    return
                types[port.name] = _satisfy_port(
                    port,
                    satisfy,
                    depth + 1,
                    visiting | {chosen.id},
                    because=f"{chosen.id} requires {port.type_id or port.name!r} here",
                    checkpoint=checkpoint,
                    kinds=(_kinds_reaching(registry, goal, port, visiting | {chosen.id})
                           if port.gathers_study() else None),
                )
            except UnroutablePinError:
                raise
            except UnroutableError as exc:
                if _comes_from_outside(port, exc, goal.constraints.source_at(chosen.id, port.name)):
                    # A switched-on optional input nothing here makes comes from outside: the
                    # pipeline gets an input for it, optional or required by its state (#460).
                    return
                if choice.pinned is None:
                    raise
                raise UnroutablePinError(
                    f"{chosen.id} is pinned to produce {type_id}, but its inputs are "
                    f"unreachable from this goal ({exc}). Pinned by {choice.pinned}"
                ) from exc

        for port in chosen.consumes:
            if port.required:
                route_port(port)
        records = _strongest(seen_inputs.get(chosen.id, []),
                             _optional_states(goal, chosen,
                                              _matched_output(chosen, type_id, states), types,
                                              grains=grains))
        seen_inputs[chosen.id] = records
        off = {r.port for r in records if r.state is InputState.OFF}
        for port in chosen.consumes:
            if not port.required and port.name not in off:
                route_port(port)
        if chosen.id in emitted:
            for step in plan.steps:
                if step.contract_id == chosen.id:
                    step.inputs = records
        if chosen.id not in emitted:
            emitted.add(chosen.id)
            plan.steps.append(
                RouteStep(
                    contract_id=chosen.id,
                    node_id=_node_id(chosen),
                    satisfies=type_id,
                    site=Site(type_id=type_id, states=states),
                    selection_tier=choice.tier,
                    selection_reason=choice.reason,
                    presence_tier=Tier.STRUCTURAL,
                    presence_reason=because,
                    # Two sources, because there are two ways a selection acquires an axis.
                    # A rule pin carries its block's methodology. A tier-2 win carries the
                    # registry's reason for ranking this contract where it does — `priority`
                    # is a bare integer and *"registry priority 10, over …"* states the
                    # mechanism, not the reason (A128, which is A76 one field over).
                    # Anything else genuinely has no axis and says nothing rather than
                    # inventing one.
                    selection_premise=(pin.premise if pin is not None else []),
                    selection_axis_reason=(
                        pin.axis_because() if pin is not None else chosen.priority_because
                    ),
                    selection_source=choice.source,
                    # A rule that fired decided this, so the rule's layer is the answer —
                    # not the layer the winning contract happens to sit in. Those differ
                    # whenever an overlay reroutes to a base-layer module, which is A22's
                    # exact shape and the case the IR used to describe backwards.
                    from_layer=(
                        pin.from_layer if pin else _layer_name(registry, chosen.id)
                    ),
                    displaced_layer=(
                        pin.displaced_layer
                        if pin
                        else _displaced_layer(registry, chosen, candidates)
                    ),
                    inputs=sorted(records, key=lambda r: r.port),
                )
            )

    for wanted in goal.want:
        satisfy(
            wanted,
            goal.constraints.states_for(wanted),
            0,
            frozenset(),
            f"the goal asks for {wanted}",
        )
    _required_where_shared(plan, registry)
    return plan


def _comes_from_outside(port: InputPort, exc: UnroutableError, source) -> bool:
    """Only when nothing at all makes the optional input's own type, and no person chose what
    feeds it. Every other refusal stands: a person's intent (MD0320, MD0321), a constraint
    (MD0608–MD0610), or a producer that was found but cannot itself be fed, which would also
    leave the steps already routed for it orphaned (second review I1, I2)."""
    if port.required or source is not None or isinstance(exc, IntentConflict | ConstraintViolation):
        return False
    own = {a.type_id for a in port.alternatives()}
    return exc.missing is not None and exc.missing[0] in own


def _strongest(before: list[InputRecord], now: list[InputRecord]) -> list[InputRecord]:
    """Per port, the stronger of two visits' states; a tie keeps the first visit's record."""
    merged = {r.port: r for r in before}
    for record in now:
        kept = merged.get(record.port)
        if kept is None or _STRENGTH[record.state] > _STRENGTH[kept.state]:
            merged[record.port] = record
    return sorted(merged.values(), key=lambda r: r.port)


def _required_where_shared(plan: RoutePlan, registry: Registry) -> None:
    """An optional input fed by the same pipeline input that another step requires is required
    here too (final review I4): every run supplies that file, so this step's constraints are
    settled at build time, not left to the run. Entry inputs are shared by type, as the
    artifact's default channels are."""
    required: dict[str, str] = {}
    for step in plan.steps:
        contract = registry.get(step.contract_id)
        states = {r.port: r.state for r in step.inputs}
        for port in contract.consumes:
            state = states.get(port.name)
            if (port.required or state is InputState.REQUIRED) and port.type_id:
                required.setdefault(port.type_id, contract.id)
    for step in plan.steps:
        contract = registry.get(step.contract_id)
        ports = {p.name: p for p in contract.consumes}
        step.inputs = [
            InputRecord(port=r.port, state=InputState.REQUIRED, by=InputDecider.ROUTER,
                        reason=f"required: {required[ports[r.port].type_id]} reads the same "
                               "file in every run")
            if r.state is InputState.OPTIONAL and ports[r.port].type_id in required
            and required[ports[r.port].type_id] != contract.id else r
            for r in step.inputs
        ]


def _feeding(registry: Registry, port: InputPort, source: SourcePin):
    """The output of a person's chosen producer that can feed `port`, or the conflict (MD0321):
    its type is another, or it lacks a state the port requires."""
    producer = registry.contracts.get(source.producer)
    for alternative in port.alternatives():
        for made in producer.produces if producer is not None else ():
            if made.type_id == alternative.type_id and alternative.states <= set(made.state):
                return made
    raise IntentConflict(
        coded("MD0321", f"you chose {source.producer} to feed {source.consumer}'s "
              f"{source.port}, and nothing it makes fits that input. Choose a tool whose "
              "output the port accepts — `mendel explain MD0321`."),
        intent=source,
    )


def _not_ruled_out(goal: Goal, registry: Registry, source: SourcePin, made,
                   absent_roles: frozenset[str]) -> None:
    """MD0322 when a person chose a tool to feed an input and also excluded it where it makes
    that output, or switched its role off: two of their own choices disagree, so both are
    named rather than reported as a type nothing makes."""
    producer = registry.contracts.get(source.producer)
    off = sorted(absent_roles & set(producer.roles)) if producer is not None else []
    site = Site(type_id=made.type_id, states=frozenset(made.state))
    if off:
        clash = f"you switched {off[0].replace('_', ' ')} off, which {source.producer} does"
    elif source.producer in goal.constraints.excluded_at(site):
        clash = f"you excluded {source.producer} where {made.type_id} is made"
    else:
        return
    raise IntentConflict(
        coded("MD0322", f"you chose {source.producer} to feed {source.consumer}'s "
              f"{source.port}, and {clash}. Keep one of the two — `mendel explain MD0322`."),
        intent=source,
    )


def _matched_output(contract: ModuleContract, type_id: str, states: frozenset[str]):
    """The output of `contract` that satisfies `type_id` with `states` here, first declared."""
    return next((o for o in contract.produces
                 if o.type_id == type_id and states <= frozenset(o.state)), None)


_STRENGTH = {InputState.OFF: 0, InputState.OPTIONAL: 1, InputState.REQUIRED: 2}


def _optional_states(goal: Goal, contract: ModuleContract, needed,
                     types: dict[str, str] | None = None,
                     on: dict[str, str] | None = None,
                     grains: Mapping[str, object] | None = None) -> list[InputRecord]:
    """Each optional input's state (#460), sorted by port.

    Off unless switched on. The router only ever makes one stronger, and says why:
    *required* when the output needed here exists only with it, and on when a constraint row
    requires it given what is on. It never turns one on from nothing; that is a person's, a
    model's (confirmed) or a rule's. A person's *off* that a need contradicts is refused."""
    records: dict[str, InputRecord] = {}
    ports = {p.name: p for p in contract.consumes}
    for port in contract.optional_ports():
        choice = goal.constraints.input_at(contract.id, port)
        # **A file the person has is used** (the operator's decision on issue 494): answering *I
        # have it* for QUAST's reference meant it to be read. On as optional, so the run may
        # still leave it empty; a person's own switch outranks it. A per-sample file is on as
        # required: a samplesheet cannot yet carry a sample that leaves it empty (#466).
        had = next((a.type_id for a in ports[port].alternatives()
                    if _have_satisfies(goal, a.type_id, frozenset(a.states))), None)
        each = had is not None and str((grains or {}).get(had, "")) == "sample"
        records[port] = (
            InputRecord(port=port, state=choice.state, reason=f"{choice.state}: you chose it",
                        by=InputDecider.PERSON)
            if choice is not None else
            InputRecord(port=port, state=InputState.REQUIRED,
                        reason=f"required: you have {had} for every sample",
                        by=InputDecider.ROUTER)
            if each else
            InputRecord(port=port, state=InputState.OPTIONAL,
                        reason=f"optional: you have {had}", by=InputDecider.ROUTER)
            if had is not None else
            InputRecord(port=port, state=InputState.OFF, reason="off: not switched on",
                        by=InputDecider.ROUTER))

    def raise_to(port: str, state: InputState, reason: str) -> None:
        current = records[port]
        if _STRENGTH[state] <= _STRENGTH[current.state]:
            return
        if current.by is InputDecider.PERSON and current.state is InputState.OFF:
            raise ConstraintViolation(coded(
                "MD0609", f"you switched {contract.id}'s {port} off, but {reason}. Switch it "
                f"on, or remove what needs it — `mendel explain MD0609`."))
        records[port] = InputRecord(port=port, state=state, reason=reason,
                                    by=InputDecider.ROUTER)

    # **What a drawing already wires** (issue 496): `on` names each port the drawing feeds and
    # why. It is required, like a port a needed output depends on.
    for port, reason in sorted((on or {}).items()):
        if port in records:
            raise_to(port, InputState.REQUIRED, reason)
    if needed is not None and needed.produced_when:
        for key in needed.produced_when:
            space, _, port = key.partition(".")
            if space == "given" and port in records:
                raise_to(port, InputState.REQUIRED,
                         f"{needed.name} is needed here, and is written only with {port}")
    changed = True
    while changed:
        changed = False
        on = {p.name for p in contract.consumes if p.required}
        on |= {p for p, r in records.items() if r.state is not InputState.OFF}
        facts = {f"given.{p}": _On(True) for p in on}
        facts.update({f"type.{p}": _On(t) for p, t in (types or {}).items() if p in on})
        for row in rows_of(contract):
            if not When.parse(row.when).matches(facts):
                continue
            subjects = [k.partition(".")[2] for k in row.when if k.startswith("given.")]
            strongest = max((records[s].state for s in subjects if s in records),
                            key=_STRENGTH.__getitem__, default=InputState.REQUIRED)
            for port in row.requires:
                if port in records and _STRENGTH[strongest] > _STRENGTH[records[port].state]:
                    raise_to(port, strongest, sentence(row))
                    changed = True
    return sorted(records.values(), key=lambda r: r.port)


class _On(NamedTuple):
    value: object


def _satisfy_port(
    port: InputPort,
    satisfy: Callable[..., None],
    depth: int,
    visiting: frozenset[str],
    because: str = "",
    checkpoint: Callable[[], Callable[[], None]] | None = None,
    kinds: list[frozenset[str]] | None = None,
) -> str:
    """Try each alternative in declaration order and take the first that routes; return its
    type, which a row on `type.<port>` reads (#464).

    **A port that gathers over the study takes one producer per kind of data** (#435): `kinds`
    groups the producers that can make its first alternative by the analysis's inputs they are
    reached from, and each group is routed with the usual choice among its members. MultiQC
    gathers FastQC's reports on the reads and QUAST's on the assemblies; FastQC and Falco, both
    on the reads, still compete. A group that cannot be routed is undone and left out.

    Order is the author's statement of preference between kinds of input — "a BAM, or
    failing that a CRAM" — so it is first-match-wins, exactly like decision-table rows.
    A port with no `accepts` has one alternative and this is the old behaviour verbatim.
    """
    alternatives = port.alternatives()
    if kinds and len(kinds) > 1:
        first, routed = alternatives[0], False
        for among in kinds:
            restore = checkpoint() if checkpoint is not None else None
            try:
                satisfy(first.type_id, first.states, depth, visiting, because, among=among)
                routed = True
            except UnroutableError:
                if restore is not None:
                    restore()
        if routed:
            return first.type_id
    failures = []
    for alternative in alternatives:
        # A refused alternative may already have emitted the steps its required inputs need;
        # they are undone, so the next alternative starts from the same plan (#464).
        restore = checkpoint() if checkpoint is not None else None
        try:
            satisfy(alternative.type_id, alternative.states, depth, visiting, because)
            return alternative.type_id
        except UnroutableError as exc:
            if restore is not None:
                restore()
            if len(alternatives) == 1:
                # One alternative, so its own message is the whole truth. Wrapping it
                # would stack "no alternative for port 'reads'" once per level of a
                # recursive route, which buries the fact at the bottom.
                raise
            failures.append(exc)
    # When nothing at all makes any alternative, the first is what the pipeline asks for from
    # outside, so the port can still be fed as an input (#464, `_comes_from_outside`).
    own = [(a.type_id, a.states) for a in alternatives]
    nothing_makes = all(f.missing is not None and (f.missing[0], f.missing[1]) in own
                        and not isinstance(f, IntentConflict | ConstraintViolation)
                        for f in failures)
    raise UnroutableError(
        f"no alternative for port {port.name!r} can be routed: "
        + "; ".join(str(f) for f in failures),
        missing=failures[0].missing if nothing_makes else None,
    )


class Choice(NamedTuple):
    """Which contract fills a site, at which tier, why, and on whose say-so.

    Was a six-tuple whose own docstring called it "one past what a tuple should carry"; the sixth
    element, `source`, is here for the reason the parameter ladder gained one — an overridden
    *producer* would otherwise stay in `needs_review()` for ever, so the count never reaches zero
    and the CLI says REVIEW on a question already settled.
    """

    contract: ModuleContract
    tier: Tier
    reason: str
    source: ValueSource = ValueSource.RESOLVER
    pinned: str | None = None
    """Who pinned it, as `UnroutablePinError` says it: a rule's condition, or a person."""
    pin: Pin | None = None


class Asked(NamedTuple):
    """A tier-4 site, its question not yet answered: a tie (invariant 8) or a rule that cannot
    apply (invariant 4, #174). The two differ only in why the question is open, what evidence it
    carries, and the order its candidates are offered in. Answering is `_answer`'s, so **deciding
    never writes to the plan** (§14.9 of the consultant build)."""

    question: ProducerAsked
    tied: list[ModuleContract]
    summary: str
    unknown: tuple[str, ...] = ()


class _Here(NamedTuple):
    """One site, everything its deciders read, computed once."""

    type_id: str
    states: frozenset[str]
    candidates: list[ModuleContract]
    ordered: list[ModuleContract]
    roles: list[str]
    rules: RuleTable | None
    premises: dict[str, object]
    rule_pin: Pin | None
    branch: Mapping[str, str] = {}
    """The tool each per-sample decision takes on this route, by decision key (#466)."""

    def rank(self, contract: ModuleContract) -> tuple[int, int, str]:
        return (_surplus(contract, self.type_id, self.states), -contract.priority, contract.id)


def _here(
    type_id: str,
    states: frozenset[str],
    candidates: list[ModuleContract],
    *,
    goal: Goal,
    rules: RuleTable | None,
    premises: dict[str, object],
    branch: Mapping[str, str] | None = None,
) -> _Here:
    # A decision names a **role**, not a type. The roles in play here are the ones the
    # candidates declare, so a rule about which aligner to use is asked only where aligners
    # compete — and a rule about duplicate handling, which used to key on the same
    # `alignment.bam`, is a different key entirely. Audit A119.
    #
    # Sorted so two candidates declaring different roles cannot make the answer depend on
    # registry iteration order, which is invariant 10.
    roles = sorted({role for c in candidates for role in c.roles})
    rule_pin = next(
        (p for p in (rules.implementation_for(r, premises) for r in roles) if p),
        None,
    ) if rules else None
    here = _Here(type_id, states, candidates, [], roles, rules, premises, rule_pin,
                 branch or {})
    return here._replace(ordered=sorted(candidates, key=here.rank))


# ── the deciders, in order: each answers its site or passes (`None`) ─────────────────────


def _by_rule(here: _Here) -> Choice | None:
    pinned = here.rule_pin
    if pinned is None:
        return None
    match = [c for c in here.candidates if c.id == pinned.value]
    if match:
        return Choice(
            match[0],
            pinned.tier(),
            pinned.reason_line(pinned.row.when),
            pinned=f"rule condition: {pinned.row.when}",
            pin=pinned,
        )
    # The pinned contract is not a candidate *here*. Load-time validation already
    # proved it exists and produces this type, so the only way to arrive is that it
    # cannot produce the requested *states* — this site is asking for something the
    # rule was not about. `alignment.bam::coordinate_sorted` has exactly one producer,
    # the sorter; the aligner rule applies one level down, on the sorter's own input,
    # where the aligners genuinely compete. Raising here instead would make every
    # state-refining step in the spine unroutable the moment a producer rule exists.
    return None


def _by_unapplied_rule(here: _Here) -> Asked | None:
    # **A rule that cannot apply is a question, not a priority win** (#174, invariant 4). The
    # alignment rule reads `read_length`; with nobody knowing it, falling through to `priority`
    # took the decision the person deferred, silently, at tier 2. Asked only where the rule
    # actually chooses between two contracts present here — a rule about aligners says nothing
    # at the sorter's site.
    if here.rules is None or here.rule_pin is not None:
        return None
    unapplied = here.rules.unapplied_implementation(here.roles, here.premises)
    if unapplied is None:
        return None
    decision, unknown = unapplied
    named = {row.then for row in decision.rows}
    taken = here.branch.get(decision.key())
    if taken is not None:
        # **A tool chosen per sample** (#466): this route is the one its samples take. Nobody
        # is asked; the step takes only the samples the rule sends it (its guard).
        match = next((c for c in here.candidates if c.id == taken), None)
        if match is not None:
            rows = [row for row in decision.rows if row.then == taken]
            return Choice(
                match, Tier.DATA_PROFILED,
                f"chosen per sample by {decision.key()}: for samples where "
                + " or ".join(", ".join(f"{k} {v}" for k, v in row.when.items()) or "always"
                              for row in rows)
                + (f" — {rows[0].because}" if rows and rows[0].because else ""),
                pinned=f"rule condition, per sample: {decision.key()}",
            )
    if sum(1 for c in here.ordered if c.id in named) < 2:
        return None
    best = here.rank(here.ordered[0])
    # The rule's contracts **and** anything tied at the top of the ranking, which the
    # rule does not know about (A125's minimap2), in rank order: the flag-only placement
    # is then the registry's priority pick rather than the first id alphabetically.
    ruled = [c for c in here.ordered if c.id in named or here.rank(c)[:2] == best[:2]]
    return _asked(
        here, ruled,
        why_open=(
            f"the {decision.key()} rule reads {', '.join(unknown) or 'a fact'}, and nobody "
            f"knows it; invariant 4 says a rule that cannot apply is a question, not a default"
        ),
        evidence=[
            Excerpt(
                locator=decision.key(),
                text=(
                    f"when {', '.join(f'{k} {v}' for k, v in row.when.items())}: {row.then}"
                    + (f" — {row.because}" if row.because else "")
                    + (f" ({row.cite or decision.cite})" if row.cite or decision.cite else "")
                )[:500],
            )
            for row in decision.rows
        ],
        candidates=[c.id for c in ruled],
        summary=f"{decision.key()} could not apply ({', '.join(unknown)} unknown)",
        unknown=tuple(unknown),
    )


def _uncontested(here: _Here) -> Choice | None:
    if len(here.ordered) != 1:
        return None
    # **Tier 2, not tier 1.** A113: "this stack holds one contract that can do it" is a
    # fact about registry contents, not about the inputs — install a second sorter
    # tomorrow and the same pipeline becomes a real choice. Tier 1 is reserved for a
    # choice the inputs genuinely remove, and calling this one tier 1 made the ladder's
    # top rung mean "the code took the short branch".
    #
    # The step's *presence* is still tier 1, and is recorded separately. That is what
    # makes this a split rather than a demotion: nothing about why the step exists has
    # changed, only the claim about why this contract fills it.
    only = here.ordered[0]
    role = ", ".join(sorted(only.roles)) or "this role"
    return Choice(only, Tier.CONVENTION, f"uncontested — nothing else in this stack fills {role}")


def _exact_states(here: _Here) -> Choice | None:
    first, second = here.ordered[0], here.ordered[1]
    if not here.rank(first)[0] < here.rank(second)[0]:
        return None
    return Choice(
        first,
        Tier.STRUCTURAL,
        f"the only contract producing {here.type_id} with exactly the required states",
    )


def _by_priority(here: _Here) -> Choice | None:
    first, second = here.ordered[0], here.ordered[1]
    if not here.rank(first)[:2] < here.rank(second)[:2]:
        return None
    return Choice(
        first,
        Tier.CONVENTION,
        f"registry priority {first.priority}, over "
        f"{', '.join(c.id for c in here.ordered[1:])}",
    )


def _tie(here: _Here) -> Asked:
    best = here.rank(here.ordered[0])
    # Only the candidates that actually tied. `ordered` is *every* candidate ranked by
    # (surplus, -priority, id), and handing all of them to a resolver that takes
    # `candidates[0]` let a contract the registry ranked **last** win on alphabetical order:
    # adding one aligner at STAR's priority installed HISAT2 at priority 0, which was not in
    # the tie at all. The artifact then said "nothing distinguishes" three contracts that
    # `priority` distinguishes deliberately. Audit A125.
    tied = [contract for contract in here.ordered if here.rank(contract)[:2] == best[:2]]
    # `what`, `why_open` and `evidence` are inherited from `Question` (Plan 2.5). Until then
    # a tier-4 producer question handed a reviewer a list of contract ids and nothing to judge
    # them on, while the forge had quoted evidence on every hole from its first day — the
    # asymmetry the spec's §7.1 is about. It also matters to door 2: the forge measured a
    # model at 69% without the question saying what it was about and 88% with.
    #
    # **The evidence is the registry's own reason for ranking each candidate.** That is what
    # `priority_because` is for, and A128 is about it being empty — so a tie between two
    # contracts that both left it blank produces citations that say so, which is itself the
    # honest report.
    #
    # The locator names the contract rather than the *layer* it came from. `_layer_name`
    # exists and would be better, but it needs the `Registry`, and the deciders do not take
    # one. Recorded as a known gap rather than done badly.
    return _asked(
        here, tied,
        why_open=(
            f"{len(tied)} contracts produce it and nothing distinguishes them; "
            f"invariant 8 says a tie is ambiguity, not a coin flip"
        ),
        evidence=[
            Excerpt(
                locator=contract.id,
                text=(
                    f"priority {contract.priority}: {contract.priority_because}"
                    if contract.priority_because
                    else f"priority {contract.priority}, with no stated reason (A128)"
                ),
            )
            for contract in sorted(tied, key=lambda c: c.id)
        ],
        candidates=sorted(c.id for c in tied),
        summary=f"nothing distinguishes {', '.join(c.id for c in here.ordered)}",
    )


_CHAIN: tuple[Callable[[_Here], Choice | Asked | None], ...] = (
    _by_rule,
    _by_unapplied_rule,
    _uncontested,
    _exact_states,
    _by_priority,
    _tie,
)


def _decide(here: _Here) -> Choice | Asked:
    """The first decider that answers. `_tie` always does, so this never falls through."""
    for decider in _CHAIN:
        decided = decider(here)
        if decided is not None:
            return decided
    raise AssertionError("_tie answers every site")


def _choose(
    type_id: str,
    states: frozenset[str],
    candidates: list[ModuleContract],
    goal: Goal,
    rules: RuleTable | None,
    resolver: AmbiguityResolver,
    plan: RoutePlan,
    premises: dict[str, object],
    branch: Mapping[str, str] | None = None,
) -> Choice:
    """Which contract produces `type_id` here: decided by the chain, a person's pin wrapping it,
    and an open question answered here — the one place a record is appended to the plan."""
    here = _here(type_id, states, candidates, goal=goal, rules=rules, premises=premises,
                 branch=branch)
    decided = _decide(here)
    pin = goal.constraints.producer_at(Site(type_id=type_id, states=states))
    by_person = _by_person(here, decided, pin) if pin is not None else None
    if by_person is not None:
        choice, record = by_person
        plan.decisions.append(record)
        return choice
    if isinstance(decided, Asked):
        choice, record = _answer(decided, resolver)
        plan.decisions.append(record)
        return choice
    return decided


def _by_person(
    here: _Here, decided: Choice | Asked, pin: ProducerPin
) -> tuple[Choice, ProducerDecision] | None:
    """A person's pin (§14.3 and §14.9 of the consultant build): it **wraps** the chain.

    `None` — the engine's choice stands — when the pinned tool is not a candidate here (the pin
    is inert at this site) or is the engine's own pick (a pin that agrees changes nothing, so
    the same bytes come out). Otherwise the pinned tool, at tier 4 with source person and the
    engine's pick and its reason kept beside it, and one `ProducerDecision` whose
    `human_override` is the pin. **The resolver is never asked**: at an open site the person's
    answer is the answer, and asking a model what it would have chosen is a charge for nothing.
    """
    match = next((c for c in here.candidates if c.id == pin.contract), None)
    engine = decided.contract.id if isinstance(decided, Choice) else None
    if match is None or engine == pin.contract:
        return None
    # **The AI's pin is the AI's** (#463): tier 4, source model, the engine's pick kept beside
    # it as for a person's, and its own reason after; it stays flagged for review.
    model = pin.by == "model"
    who = "the AI" if model else "you"
    because = f"; because {pin.because}" if model and pin.because else ""
    if isinstance(decided, Choice):
        reason = (f"{who} chose {pin.contract} over {engine}, the engine's pick: "
                  f"{decided.reason}{because}")
        why_open = ("the AI chose another tool than the engine's" if model
                    else "a person chose another tool than the engine's")
        unknown: tuple[str, ...] = ()
    else:
        reason = f"{who} chose {pin.contract}; {decided.question.why_open}{because}"
        why_open, unknown = decided.question.why_open, decided.unknown
    question = ProducerAsked(
        node_id=_node_id(match),
        subject=f"producer:{here.type_id}",
        what=f"which contract produces {here.type_id}",
        why_open=why_open,
        candidates=sorted(c.id for c in here.candidates),
        states=sorted(here.states),
    )
    authored = ({"model_override": pin.contract, "model_override_by": "builder-agent"} if model
                else {"human_override": pin.contract})
    record = ProducerDecision(
        key=question.key(),
        subject=question.subject,
        candidates=question.candidates,
        chosen=pin.contract,
        reason=reason,
        confidence=1.0,
        resolved_by="model" if model else "person",
        unknown=list(unknown),
        **authored,
    )
    choice = Choice(match, Tier.AMBIGUOUS, reason,
                    ValueSource.MODEL if model else ValueSource.HUMAN,
                    pinned="the AI's choice" if model else "your choice")
    return choice, record


def _asked(
    here: _Here,
    tied: list[ModuleContract],
    *,
    why_open: str,
    evidence: list[Excerpt],
    candidates: list[str],
    summary: str,
    unknown: tuple[str, ...] = (),
) -> Asked:
    return Asked(
        question=ProducerAsked(
            node_id=_node_id(tied[0]),
            subject=f"producer:{here.type_id}",
            what=f"which contract produces {here.type_id}",
            why_open=why_open,
            candidates=candidates,
            evidence=evidence,
            states=sorted(here.states),
        ),
        tied=tied,
        summary=summary,
        unknown=unknown,
    )


def _answer(asked: Asked, resolver: AmbiguityResolver) -> tuple[Choice, ProducerDecision]:
    """A tier-4 producer question, answered by the resolver, with the record to append."""
    ambiguity, tied = asked.question, asked.tied
    resolution = resolver.resolve(ambiguity)
    # The answer must *select*, not merely be recorded. Until 2026-08-06 this returned
    # `ordered[0]` and the resolver was consulted afterwards, at the bottom of `resolve()`,
    # purely to fill in a DecisionRecord — so a replayed or human-overridden module choice
    # was accepted, written into the published bundle, and discarded. Nothing was wrong in
    # output, because the only shipped resolver returns the candidate this code already
    # picked; that agreement is exactly what hid it. Audit A8.
    #
    # Falling back to `ordered[0]` when the answer is not a candidate keeps the same
    # posture `ReplayResolver._still_applies` already takes towards a record whose options
    # have moved: a forged or stale answer is not trusted, it is ignored.
    chosen = next((c for c in tied if c.id == resolution.value), tied[0])
    record = ProducerDecision(
        key=ambiguity.key(),
        subject=ambiguity.subject,
        candidates=ambiguity.candidates,
        # What was built, not what was asked for. Recording `resolution.value` here
        # would let the record drift from the pipeline again the moment the fallback
        # above fires, which is the defect one level down.
        chosen=chosen.id,
        reason=resolution.why,
        confidence=resolution.confidence,
        resolved_by=resolution.by,
        unknown=list(asked.unknown),
    )
    # What actually happened, not what happens by default. It read "chosen by id order"
    # unconditionally — true when the fallback fires, and false when a resolver answered,
    # which is the case a reviewer most needs described correctly: the record said the
    # machine shrugged when a person had decided. A33.
    how = (
        f"chosen by id order ({resolution.by} did not name a candidate)"
        if chosen.id != resolution.value
        else f"chosen by {resolution.by}: {resolution.why}"
    )
    return (
        Choice(
            chosen,
            Tier.AMBIGUOUS,
            f"{asked.summary}; {how}",
            # A replayed human override keeps tier 4 and clears the *review*, never the tier.
            # The fallback above means `chosen` may not be what the resolver named, so this
            # asks whether the answer was actually taken: crediting a person with a choice the
            # router made instead is the mirror of A8, where a record stated a choice the
            # pipeline did not make.
            resolution.how if chosen.id == resolution.value else ValueSource.RESOLVER,
        ),
        record,
    )
