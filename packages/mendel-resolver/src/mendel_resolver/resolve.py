"""Turn a routed goal into a fully evidenced pipeline IR.

Resolution validates declared types, builds rule premises, routes producers, wires compatible
outputs to inputs, resolves parameters through the four-tier ladder, and records every ambiguity.
Values and selections retain the tier, source, reason, and premise evidence that justify them.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from comeni_core.artifact import outputs
from comeni_core.declared.constraints import Verdict, condition_words, evaluate, setup_of
from comeni_core.declared.contract import InputPort, ModuleContract, OutputPort, Param
from comeni_core.declared.fact_kinds import fact_kind
from comeni_core.declared.inspection import InspectionCatalogue
from comeni_core.declared.measurement import MeasurementRegistry
from comeni_core.declared.registry import Registry
from comeni_core.declared.vocabulary import UnknownTypeError, Vocabulary
from comeni_core.diagnostics import coded
from comeni_core.goal.asked import (
    InputState,
    ProducerPin,
    RoleAbsence,
)
from comeni_core.goal.premise import PremiseRecord
from comeni_core.plan.at_run import (
    AtRun,
    AtRunFact,
    AtRunFallback,
    AtRunSource,
    Confirm,
    Guard,
    MetaAtRun,
)
from comeni_core.plan.decision import (
    DecisionRecord,
    FactDecision,
    ParamAsked,
    ParamDecision,
    SourceAsked,
    SourceDecision,
)
from comeni_core.plan.ir import (
    EntryType,
    IREdge,
    IRNode,
    Overrode,
    Parts,
    PartsMerger,
    PipelineIR,
    ResolvedValue,
    Tier,
)
from comeni_core.plan.tiers import Grain, PremiseOrigin, ValueSource

from mendel_resolver import at_run
from mendel_resolver.goal import Goal
from mendel_resolver.ports import AmbiguityResolver, FlagOnlyResolver
from mendel_resolver.premises import Premise, build_premises
from mendel_resolver.router import (
    ConstraintViolation,
    IntentConflict,
    UnroutableError,
    _have_satisfies,
    route,
)
from mendel_resolver.router import _layer_name as _layer_of
from mendel_resolver.rules import RuleTable
from mendel_resolver.rules.format import FactRef


@dataclass(frozen=True, slots=True)
class ParamContext:
    """The fixed resolution inputs shared by every parameter of one node."""

    node_id: str
    roles: tuple[str, ...]
    implementation: str
    from_layer: str | None
    goal: Goal
    rules: RuleTable
    premises: Mapping[str, Premise]
    resolver: AmbiguityResolver
    backed: Mapping[str, object]
    measurements: MeasurementRegistry | None = None
    at_run: "Mapping[str, at_run.Needed]" = None  # type: ignore[assignment]
    """This node's settings to decide at run time, by parameter name (#217)."""
    deferring: frozenset = frozenset()
    """`(contract id, param)` settings this pass asks nobody about: they may be decided at run
    time, which the next pass settles."""


def _constraints_hold(contract: ModuleContract, node: IRNode,
                      types: dict[str, str] | None = None) -> Verdict:
    """The step's constraints once its parameters are resolved (#460). A connection a row
    forbids, or an input a row requires and cannot have, is refused at build time; a row that
    depends on an input each run may leave empty is left to the run."""
    verdict = evaluate(contract, setup_of(contract, node, types))
    why = "; ".join(verdict.sentences) or "its constraints"
    if verdict.missing:
        # An input is connected; a setting is set (#467). A row may require either.
        ports = {p.name for p in contract.consumes}
        inputs = [m for m in verdict.missing if m in ports or m.startswith("one of ")]
        settings = [m for m in verdict.missing if m not in inputs]
        needs = "; ".join(
            [f"{', '.join(inputs)}, which {'is' if len(inputs) == 1 else 'are'} not connected"]
            * bool(inputs)
            + [f"{', '.join(settings)}, which {'is' if len(settings) == 1 else 'are'} not set"]
            * bool(settings))
        raise ConstraintViolation(coded(
            "MD0609", f"{contract.id} needs {needs}: {why} — `mendel explain MD0609`."))
    if verdict.forbidden:
        raise ConstraintViolation(coded(
            "MD0610", f"{contract.id} cannot have {', '.join(verdict.forbidden)} with these "
            f"settings: {why} — `mendel explain MD0610`."))
    return verdict


def _not_withheld(withheld: list, port: InputPort, consumer: str) -> None:
    """MD0608 when the only output that could feed `port` is one its step does not write."""
    for _node, output, producer in withheld:
        for alternative in port.alternatives():
            if alternative.accepts(output.type_id, output.state):
                raise ConstraintViolation(coded(
                    "MD0608", f"{consumer}'s {port.name} needs {producer}'s {output.name}, "
                    f"which is written only with {condition_words(output.produced_when)}, and "
                    "this pipeline's "
                    "settings do not meet that — `mendel explain MD0608`."))


def resolve(
    goal: Goal,
    registry: Registry,
    rules: RuleTable,
    measurements: MeasurementRegistry,
    *,
    vocabulary: Vocabulary,
    resolver: AmbiguityResolver | None = None,
    layer_names: Sequence[str] = (),
    prior: Sequence[DecisionRecord] = (),
    facts_read: Mapping[str, frozenset[str] | None] | None = None,
    inspection: InspectionCatalogue | None = None,
) -> PipelineIR:
    """Resolve ``goal`` against one loaded registry stack.

    A tool chosen per sample (#466, `at_run.branch_points`) is routed once for each tool its
    rows can reach, and the routes merged: steps on every route are shared, the others take
    only the samples their tool's rows send them (`IRNode.guard`). One branch point per
    pipeline; any other stays the question it is today. See `_resolve_route` for one route.
    """
    measurements.check_varies(goal)
    _check_units(goal, vocabulary)
    _check_tables(goal, vocabulary)
    args = dict(vocabulary=vocabulary, layer_names=layer_names, prior=prior,
                facts_read=facts_read, inspection=inspection)
    ir = _with_units(_resolve_branches(goal, registry, rules, measurements, resolver, args),
                     goal, registry)
    return _with_parts(ir, goal, registry, vocabulary)


def _resolve_branches(goal: Goal, registry: Registry, rules: RuleTable,
                      measurements: MeasurementRegistry, resolver: AmbiguityResolver | None,
                      args: dict) -> PipelineIR:
    """The goal routed, once, or once per tool of a tool chosen per sample and merged."""
    premises = build_premises(goal=goal, derivations=rules.derivations,
                              measurements=measurements)
    points = at_run.branch_points(registry, rules, premises, measurements, goal)
    if not points:
        return _resolve_route(goal, registry, rules, measurements, resolver=resolver, **args)
    point = points[0]
    remembering = _Remembering(resolver or FlagOnlyResolver())
    measured = tuple(f for f in point.facts if point.source(f) is not AtRunSource.CELL)
    routes = [
        _resolve_route(goal, registry, rules, measurements, resolver=remembering,
                       branch={point.decision.key(): tool}, branch_facts=measured, **args)
        for tool in point.outcomes
    ]
    if not any(n.contract_id in point.outcomes for route in routes for n in route.nodes):
        # The goal never reaches the choice (final review C1): nothing to branch.
        return _resolve_route(goal, registry, rules, measurements, resolver=remembering, **args)
    backed = {record.key: record.person_answer for record in args["prior"] if record.by_person}
    return _merged(point, routes, registry, measurements, goal, remembering, backed)


def _resolve_route(
    goal: Goal,
    registry: Registry,
    rules: RuleTable,
    measurements: MeasurementRegistry,
    *,
    vocabulary: Vocabulary,
    resolver: AmbiguityResolver | None = None,
    layer_names: Sequence[str] = (),
    prior: Sequence[DecisionRecord] = (),
    facts_read: Mapping[str, frozenset[str] | None] | None = None,
    inspection: InspectionCatalogue | None = None,
    branch: Mapping[str, str] | None = None,
    branch_facts: Sequence[str] = (),
) -> PipelineIR:
    """Resolve one route of ``goal``, deciding at run time the settings whose rule waits on a
    fact only the pipeline can measure (#217).

    Once, as always; and when such a setting exists, again with the measurements wanted too, so
    the steps that measure them join the graph. The second graph must hold the first one
    whole: measuring adds steps, it never moves one. `branch`: the tool each per-sample choice
    takes on this route; `branch_facts`: the facts its guard reads that the run measures. See
    `_resolve_once` for the rest.
    """
    args = dict(vocabulary=vocabulary, resolver=resolver, layer_names=layer_names,
                prior=prior, facts_read=facts_read, branch=branch or {})
    premises = build_premises(goal=goal, derivations=rules.derivations,
                              measurements=measurements)
    answered = frozenset(record.key for record in prior
                         if record.by_person)
    # **The real resolver routes; settings that may be decided in the run wait.** The first
    # pass asks every question but those, so the route it makes is the one that will be
    # measured; the pass after replays its answers and either decides each waiting setting in
    # the run or asks it, once (final review: a discovery pass that guessed the route moved
    # whenever a model broke a tie differently).
    deferring = at_run.deferrable(registry, rules, premises, measurements, goal, answered)
    # Every pass asks through this, so a question reaches the real resolver once, and a later
    # pass gets the very answer the first did: its value, its reason and who gave it.
    remembering = _Remembering(resolver or FlagOnlyResolver())
    args["resolver"] = remembering
    first = _resolve_once(goal, registry, rules, measurements, deferring=deferring, **args)
    needs = at_run.needed(first, registry, rules, premises, measurements, goal, answered)
    # `inspection`: the measurers, for confirming estimates; without it nothing is confirmed.
    estimates = at_run.estimates(first, registry, goal, inspection)
    if not deferring and not needs and not estimates and not branch_facts:
        return first

    def again(which: Goal, plan=None) -> PipelineIR:
        """Another pass, through the same remembering resolver: no question is asked twice."""
        return _resolve_once(which, registry, rules, measurements, at_run_plan=plan, **args)

    if not needs and not estimates and not branch_facts:
        return again(goal)
    # Only what a step measures is routed for; a fact from the samplesheet needs no step (#466).
    facts = sorted({f for need in needs for f in need.measured()} | set(branch_facts))
    measured = sorted({*facts, *(e.fact for e in estimates)})
    wanted = [f"measurement.{fact}" for fact in measured
              if f"measurement.{fact}" not in goal.want]
    widened = goal.model_copy(update={"want": [*goal.want, *wanted]})
    plan: dict[str, dict[str, at_run.Needed]] = {}
    for need in needs:
        plan.setdefault(need.node_id, {})[need.param] = need
    try:
        second = again(widened, plan)
    except UnroutableError:
        # A measurer this goal cannot feed: the settings are what they were before measuring
        # existed, questions included.
        return again(goal)
    kept = {node.id: node.contract_id for node in second.nodes}
    moved = [n.id for n in first.nodes if kept.get(n.id) != n.contract_id]
    edges = {edge.model_dump_json() for edge in second.edges}
    if moved or not {edge.model_dump_json() for edge in first.edges} <= edges:
        if not needs and not branch_facts:
            # Only confirmations asked for the second route, and they are optional: a build
            # that stood before them is never refused because of them (Task 8 review).
            return again(goal)
        raise ValueError(coded(
            "MD0329",
            f"routing again to measure {', '.join(measured)} moved {moved or 'an edge'}: "
            "measuring may add steps to a pipeline and never change one — "
            "`mendel explain MD0329`."))
    # Which step measures each fact is read off the graph the router made, never guessed.
    measuring = {
        fact: next(node for node in second.nodes
                   if f"measurement.{fact}" in {p.type_id for p in
                                                 registry.get(node.contract_id).produces})
        for fact in measured
    }
    second.confirms = [
        Confirm(measurement=e.fact, estimate=e.value, measured_at=measuring[e.fact].id,
                used_by=list(e.used_by))
        for e in estimates
    ]
    _name_the_measurers(second, {fact: measuring[fact].contract_id for fact in facts})
    _say_why_it_measures(second, measuring, needs, estimates, branch or {}, branch_facts)
    second.meta_at_run = [
        MetaAtRun(measurement=fact, meta_key=fact, type_id=measurements.get(fact).describes,
                  measured_at=measuring[fact].id, measured_port=fact)
        for fact in facts
    ]
    return second


class _Remembering:
    """The resolver a build asks through: each question once, its answer kept for any later
    pass, so every pass of one build sees the same answers and the real resolver, a model or a
    replay of a person's record, is never asked twice."""

    def __init__(self, inner: AmbiguityResolver) -> None:
        self.inner = inner
        self._said: dict[str, object] = {}

    def resolve(self, ambiguity):
        key = ambiguity.key()
        if key not in self._said:
            self._said[key] = self.inner.resolve(ambiguity)
        return self._said[key]


def _say_why_it_measures(ir: PipelineIR, measuring: Mapping[str, IRNode],
                         needs: Sequence["at_run.Needed"],
                         estimates: Sequence["at_run.Estimate"],
                         branch: Mapping[str, str] = {},  # noqa: B006 - read only
                         branch_facts: Sequence[str] = ()) -> None:
    """A measuring step's presence says what it measures and for whom: nobody asked for it,
    the build added it (Task 8 review)."""
    said: dict[str, list[str]] = {}
    for fact in branch_facts:
        for key in branch:
            said.setdefault(measuring[fact].id, []).append(
                f"measures {fact} in the run, for {key}: each sample's tool")
    for need in needs:
        for fact in sorted(need.measured()):
            said.setdefault(measuring[fact].id, []).append(
                f"measures {fact} in the run, for {need.node_id}.{need.param}")
    for estimate in estimates:
        said.setdefault(measuring[estimate.fact].id, []).append(
            f"confirms {estimate.fact}, estimated on part of the data, on all of it: "
            f"{', '.join(estimate.used_by)} rest on it")
    for node in ir.nodes:
        if node.id in said:
            node.presence = node.presence.model_copy(
                update={"reason": "; ".join(sorted(set(said[node.id])))})


def _name_the_measurers(ir: PipelineIR, measured_by: Mapping[str, str]) -> None:
    """Each run-time setting names the step that actually measures its fact."""
    for node in ir.nodes:
        for binding in node.params:
            lookup = binding.value.at_run
            if lookup is None:
                continue
            facts = [f.model_copy(update={"measured_by": measured_by[f.measurement]})
                     if f.source not in (AtRunSource.CELL, AtRunSource.FOLDED) else f
                     for f in lookup.facts]
            named = lookup.model_copy(update={"facts": facts})
            by = {f.measurement: f.measured_by for f in facts}
            binding.value = binding.value.model_copy(update={
                "at_run": named,
                "reason": _at_run_reason(named),
                "premise": [p.model_copy(update={"by": by[p.id]}) if by.get(p.id) else p
                            for p in binding.value.premise],
            })


def _resolve_once(
    goal: Goal,
    registry: Registry,
    rules: RuleTable,
    measurements: MeasurementRegistry,
    *,
    vocabulary: Vocabulary,
    resolver: AmbiguityResolver | None = None,
    layer_names: Sequence[str] = (),
    prior: Sequence[DecisionRecord] = (),
    facts_read: Mapping[str, frozenset[str] | None] | None = None,
    at_run_plan: Mapping[str, Mapping[str, "at_run.Needed"]] | None = None,
    deferring: frozenset = frozenset(),
    branch: Mapping[str, str] | None = None,
) -> PipelineIR:
    """Resolve ``goal`` against one loaded registry stack.

    ``prior`` supplies independent evidence for values claimed as human decisions. An unbacked
    human claim is demoted and remains reviewable. ``facts_read`` maps each contract to profile
    facts read by its implementation; missing facts become reviewable decisions. Passing ``None``
    means no conformance inventory was supplied and preserves the ordinary resolver boundary.
    """
    # A29. `Annotated[str, "type-id"]` says somebody named this; it does not say the name
    # is of a declared type. `router._have_satisfies` only *compares*, so a `have` entry
    # that satisfies nothing was never looked up and never rejected — and a patient name
    # and a filesystem path reached the publication payload as `type_id`, with a sentence of
    # clinical notes as a `required_states` key.
    #
    # Keyword and **required**, like `measurements` and for the same reason A2 gives: an
    # optional guard is the guard the next verb forgets. `mendel upgrade` is the verb that
    # matters here, because its goal comes from a stranger's bundle rather than from a file
    # the operator wrote.
    _declared_types(goal, vocabulary)
    # A56. What a *person* actually answered, keyed by decision. Built from the caller's
    # records, so a resolver claiming `HUMAN` cannot also supply the proof of it.
    backed = {record.key: record.person_answer for record in prior if record.by_person}
    # Invariant 15 was enforced in `mendel build`'s own re-route through
    # `MeasurementRegistry.profile()` — an application-layer step, which is not a property
    # of anything. `mendel upgrade` takes its goal from a bundle rather than a file, so the
    # one verb that reads something a stranger wrote was the one verb with no check, and a
    # bundle carrying `sample_name: PATIENT-00417` upgraded to exit 0 with the string in
    # the new IR. A guard in a caller is a guard the next caller forgets.
    #
    # Required rather than defaulted, deliberately: an optional guard is the same guard
    # one keyword away from being forgotten again. Audit 2026-08-06, A2.
    for measured in goal.profile.measurements:
        measurements.check(measured.measurement, measured.value)

    resolver = resolver or FlagOnlyResolver()
    # Built once, here, and threaded. Not rebuilt per decision: a premise set is a function
    # of the goal and the derivations, so building it twice is two chances to build it
    # differently — and `same goal in -> same pipeline out` is the claim that would pay.
    premises = build_premises(goal=goal, derivations=rules.derivations, measurements=measurements)
    # A `presence: absent` decision is read here rather than inside `route()`, because it is
    # a *decision* and the router does not hold a rule table's semantics — it holds a graph.
    # Roles rather than contract ids for the same reason the decision targets one.
    absent = frozenset(
        role
        for role in _roles_in(registry)
        if (fired := rules.presence_for(role, premises)) is not None and fired.value == "absent"
    )
    # **A person's switched-off roles join the rules'** (A1): the same semantics, a different
    # author. When the goal cannot be reached with them, the one that blocks it is named.
    person = goal.constraints.roles_absent()
    try:
        plan = route(goal, registry, rules, resolver, premises=premises,
                     absent_roles=absent | person, branch=branch, grains=vocabulary.grains)
    except IntentConflict:
        raise
    except UnroutableError as exc:
        blocking = _blocking_absence(goal, registry, rules, premises, absent, person)
        if blocking is None:
            raise
        raise IntentConflict(
            coded("MD0319", f"you switched off the role {blocking.role!r}, and this goal needs "
                  f"it: {exc}. Turn it back on, or stop asking for what only it leads to — "
                  "`mendel explain MD0319`."),
            intent=blocking,
        ) from exc
    ir = PipelineIR(
        profile=goal.profile,
        registry_layers=list(layer_names),
        # Read off the loaded data rather than passed in: a displacement is a fact each
        # loader discovered, and asking the caller to forward it is asking them to forget.
        # A published pipeline whose overlay quietly rerouted it is unauditable.
        #
        # All four kinds, in loader order (`layers.Layers.displaced` is the same list). This
        # read measurements+contracts alone for a plan and a half, so an overlay `vocabularies/`
        # or `rules/` block reached the published artifact recording nothing (A51) — A23/A24
        # gave those kinds a `Displacement`, but `resolve()` never collected it. Each kind now
        # carries its own list, so completeness is a property of the arguments, not of the
        # caller remembering to forward a fifth thing.
        displaced=[
            *measurements.displaced,
            *vocabulary.displaced,
            *registry.displaced,
            *rules.displaced,
        ],
    )
    # Every output emitted so far, in order. Keyed on type_id alone this was a dict, so the
    # last producer of a type won and SAMTOOLS_INDEX's `.bai` was handed to featureCounts —
    # valid Nextflow, no flag, and `-stub-run` cannot catch it because nf-core stubs never
    # read their inputs. A consumer must be fed a source that satisfies its required states.
    produced: list[tuple[str, str, str, frozenset[str]]] = []
    # Outputs a step writes only under a condition this pipeline does not meet (#460).
    withheld: list[tuple[str, OutputPort, str]] = []

    for step in plan.steps:
        contract = registry.get(step.contract_id)
        node = IRNode(
            id=step.node_id,
            contract_id=contract.id,
            site=step.site,
            selection=ResolvedValue(
                value=contract.id,
                tier=step.selection_tier,
                source=step.selection_source,
                reason=step.selection_reason,
                premise=step.selection_premise,
                axis_reason=step.selection_axis_reason,
                from_layer=step.from_layer,
                displaced_layer=step.displaced_layer,
            ),
            # Why the step is here at all — a downstream port required its output, or the
            # goal asked for it. Structural in both cases, and separate from `selection`
            # because which contract fills it very often is not. A113.
            presence=ResolvedValue(
                value=None,
                tier=step.presence_tier,
                reason=step.presence_reason or "required by the pipeline",
            ),
            inputs=step.inputs,
        )

        # The contract's layer is distinct from the layer whose rule selected the step.
        context = ParamContext(
            node_id=node.id,
            roles=tuple(contract.roles),
            implementation=contract.id,
            from_layer=_layer_of(registry, contract.id),
            goal=goal,
            rules=rules,
            premises=premises,
            resolver=resolver,
            backed=backed,
            measurements=measurements,
            at_run=(at_run_plan or {}).get(step.node_id, {}),
            deferring=deferring,
        )
        for param in contract.params:
            value, decision = _resolve_param(param, context)
            node.set_param(param.name, value)
            if decision is not None:
                ir.decisions.append(decision)

        # **What a tool reads comes from somewhere** (#338): a fact its code reads off the
        # sample's label, and nobody supplied, is tier 4, as an unsupplied setting is.
        known = {entry.measurement for entry in goal.profile.measurements}
        for fact in sorted((facts_read or {}).get(contract.id) or ()):
            if fact in known:
                continue
            ir.decisions.append(
                FactDecision(
                    key=f"{node.id}.fact.{fact}",
                    subject=fact,
                    reason=f"{contract.id} reads {fact}, and it is not known",
                    resolved_by="flag-only",
                    candidates=_values_of(measurements.get(fact)),
                    unknown=[fact],
                )
            )

        off = {r.port for r in node.inputs if r.state is InputState.OFF}
        # Sources first: a row on `type.<input>` reads the type each one connects (#464).
        sources = {}
        types: dict[str, str] = {}
        for port in contract.consumes:
            if port.name in off:
                continue
            pinned = goal.constraints.source_at(contract.id, port.name)
            sources[port.name] = _source_for(
                produced, port, node.id, ir.decisions, resolver,
                pinned=_node_of(ir, pinned.producer) if pinned else None)
            alternatives = port.alternatives()
            held_at = next((n for n, a in enumerate(alternatives)
                            if _have_satisfies(goal, a.type_id, a.states)), None)
            held = alternatives[held_at].type_id if held_at is not None else None
            source = sources[port.name]
            # The router takes the first alternative it can satisfy, and the pipeline's own
            # input satisfies one at once: a produced later alternative must not override it,
            # or the step is wired and checked with a type the router never chose (#464).
            if source is not None and pinned is None and held_at is not None and held_at < next(
                    n for n, a in enumerate(alternatives)
                    if a.accepts(source[2], source[3])):
                sources[port.name] = None
            if sources[port.name] is not None:
                types[port.name] = sources[port.name][2]
            elif held is not None or (not port.required and not port.type_id):
                # A switched-on optional input fed from outside asks for its first alternative.
                entry = held if held is not None else alternatives[0].type_id
                types[port.name] = entry
                if len(alternatives) > 1 or not port.type_id:
                    node.entry_types.append(EntryType(port=port.name, type_id=entry))
        verdict = _constraints_hold(contract, node, types)
        for port in contract.consumes:
            if port.name in off:
                continue
            source = sources[port.name]
            if source is None and not any(_have_satisfies(goal, a.type_id, a.states)
                                          for a in port.alternatives()):
                _not_withheld(withheld, port, contract.id)
            if source is not None:
                from_node, from_port, type_id, states = source
                ir.edges.append(
                    IREdge(
                        from_node=from_node,
                        from_port=from_port,
                        to_node=node.id,
                        to_port=port.name,
                        # The type the *source* emits, which for a single-alternative port
                        # is the port's own type and for an `accepts` port is whichever
                        # alternative actually matched.
                        type_id=type_id,
                        states=states,
                    )
                )

        for port in contract.produces:
            if port.name in verdict.produced:
                produced.append((node.id, port.name, port.type_id, port.state))
            else:
                withheld.append((node.id, port, contract.id))

        ir.nodes.append(node)

    _gather_every_producer(ir, registry, goal, produced)

    # Already resolved and recorded, by `route()`, where the answer could still change the
    # selection. This loop used to call `resolver.resolve()` itself — after `ir.nodes` and
    # `ir.edges` were built — so the answer went into a record and nowhere else, and asking
    # a second time is a second chance to disagree with the pipeline that exists. With a
    # model behind the port it is also a second charge. Audit 2026-08-06, A8.
    ir.decisions.extend(plan.decisions)

    return ir


def _gather_every_producer(ir: PipelineIR, registry: Registry, goal: Goal,
                           produced: list[tuple[str, str, str, frozenset[str]]]) -> None:
    """**A port that gathers over the study takes every step that makes what it reads** (#435):
    one output from each, its first that qualifies, so QUAST's three reports do not reach MULTIQC
    three times. Not its own step or one after it, which MULTIQC's own aggregated report would
    otherwise be. A person who chose the port's source keeps only theirs. The steps are then
    ordered so each comes after what feeds it."""
    added = False
    for node in list(ir.nodes):
        contract = registry.get(node.contract_id)
        off = {r.port for r in node.inputs if r.state is InputState.OFF}
        for port in contract.consumes:
            if not port.gathers_study() or port.name in off:
                continue
            if goal.constraints.source_at(contract.id, port.name) is not None:
                continue
            wired = [e for e in ir.edges if e.to_node == node.id and e.to_port == port.name]
            if not wired:
                continue
            alternative = next(a for a in port.alternatives()
                               if a.accepts(wired[0].type_id, wired[0].states))
            after = _downstream(ir, node.id)
            feeding = {e.from_node for e in wired}
            for from_node, from_port, type_id, states in produced:
                if from_node in after or from_node in feeding:
                    continue
                if alternative.accepts(type_id, states):
                    feeding.add(from_node)
                    ir.edges.append(IREdge(from_node=from_node, from_port=from_port,
                                           to_node=node.id, to_port=port.name,
                                           type_id=type_id, states=states))
                    added = True
    if added:
        ir.nodes = _ordered([ir], {n.id: n for n in ir.nodes}, ir.edges)


def _node_of(ir: PipelineIR, contract_id: str) -> str | None:
    """The node a contract was placed as, so far."""
    return next((n.id for n in ir.nodes if n.contract_id == contract_id), None)


def _source_for(
    produced: list[tuple[str, str, str, frozenset[str]]],
    port: InputPort,
    node_id: str,
    decisions: list[DecisionRecord],
    resolver: AmbiguityResolver,
    *,
    pinned: str | None = None,
) -> tuple[str, str, str, frozenset[str]] | None:
    """Pick an upstream output that actually satisfies this port.

    Matching on `type_id` alone is what wired an index file into featureCounts. A source
    qualifies only if its emitted states are a superset of the port's required states —
    the same test `Registry.producers_of` uses, applied to what the pipeline has actually
    built rather than to what the registry could build.

    Among qualifying sources the one with the **smallest surplus** wins — fewest states
    beyond those asked for — which is the same rule `router.py` uses when ranking producers,
    and for the same reason: asking for a coordinate-sorted BAM should get a coordinate-sorted
    BAM, not whatever the pipeline most recently refined it into. Ties break on emission
    order, latest first.

    When more than one source is equally good that is a genuine choice, so it is recorded at
    tier 4 rather than taken silently — invariant 8 applied inside the graph rather than at
    its edges.

    A port may declare several alternatives; they are tried in declaration order and the
    first with any qualifying source wins, matching how the router picked which one to
    route. `prefer` then breaks ties *within* that alternative — it never promotes a later
    alternative over an earlier one, because alternative order is the author saying which
    kind of input they would rather have.
    """
    for alternative in port.alternatives():
        qualifying = [
            source
            for source in produced
            if alternative.accepts(source[2], source[3])
        ]
        if qualifying:
            required = alternative.states
            break
    else:
        return None

    def surplus(source: tuple[str, str, str, frozenset[str]]) -> int:
        return len(source[3] - required)

    # **A person chose this port's source** (A1, a `SourcePin`): it wires, and it is recorded as
    # theirs whenever it differs from what the smallest surplus would have taken.
    if pinned is not None:
        theirs = [source for source in qualifying if source[0] == pinned]
        if theirs:
            engine = min(qualifying, key=lambda s: (surplus(s), -produced.index(s)))
            if theirs[-1] != engine:
                chosen_ref = f"{theirs[-1][0]}.{theirs[-1][1]}"
                decisions.append(
                    SourceDecision(
                        key=f"{node_id}.source:{port.name}",
                        subject=f"source:{port.name}",
                        candidates=sorted(f"{n}.{p}" for n, p, _, _ in qualifying),
                        chosen=chosen_ref,
                        human_override=chosen_ref,
                        reason=f"you chose {theirs[-1][0]} to feed {port.name}, over "
                               f"{engine[0]}",
                        confidence=1.0,
                        resolved_by="person",
                    )
                )
            return theirs[-1]

    best = min(surplus(source) for source in qualifying)
    equally_good = [source for source in qualifying if surplus(source) == best]
    if port.gathers_study():
        # Every one is gathered (#435, `_gather_every_producer`), so there is nothing to ask.
        return equally_good[-1]
    if port.prefer and len(equally_good) > 1:
        preferred = [source for source in equally_good if port.prefer <= source[3]]
        equally_good = preferred or equally_good
    chosen = equally_good[-1]
    if len(equally_good) > 1:
        ambiguity = SourceAsked(
            node_id=node_id,
            subject=f"source:{port.name}",
            candidates=sorted(f"{n}.{p}" for n, p, _, _ in equally_good),
            type_id=chosen[2],
            required=sorted(required),
        )
        resolution = resolver.resolve(ambiguity)
        # The answer selects. This used to compute `equally_good[-1]`, call the resolver,
        # and then record `chosen=f"{chosen[0]}.{chosen[1]}"` — overwriting the resolver's
        # answer in the very statement that recorded it, so a published bundle could
        # contradict its own pipeline with no mutation at all. Audit 2026-08-06, A8.
        #
        # A non-candidate answer falls back rather than being trusted, exactly as
        # `router._choose` and `ReplayResolver._still_applies` do.
        chosen = next(
            (s for s in equally_good if f"{s[0]}.{s[1]}" == resolution.value),
            equally_good[-1],
        )
        decisions.append(
            SourceDecision(
                key=ambiguity.key(),
                subject=ambiguity.subject,
                candidates=ambiguity.candidates,
                # What was wired, not what was asked for.
                chosen=f"{chosen[0]}.{chosen[1]}",
                reason=resolution.why,
                confidence=resolution.confidence,
                resolved_by=resolution.by,
            )
        )
    return chosen


def _blocking_absence(goal, registry, rules, premises, absent, person) -> RoleAbsence | None:
    """The first of the person's switched-off roles (sorted) without which the goal routes, or
    `None` when the goal fails for another reason. Deterministic: roles are tried in order."""
    for role in sorted(person):
        try:
            route(goal, registry, rules, FlagOnlyResolver(), premises=premises,
                  absent_roles=absent | (person - {role}))
        except UnroutableError:
            continue
        return RoleAbsence(role=role)
    return None


def _values_of(measurement) -> list:
    """The answers a person can give: an enum's values, or yes and no."""
    return fact_kind(measurement.kind).choices(measurement.values) or []


def _roles_in(registry: Registry) -> list[str]:
    """Every role some contract in this stack fills, sorted.

    Sorted because the set it builds feeds a routing decision, and an iteration order that
    depends on registry insertion is exactly what invariant 10 forbids — even where the
    result is a set and the order cannot show. It costs nothing and it removes the question.
    """
    return sorted({role for contract in registry.all() for role in contract.roles})


def _resolve_param(
    param: Param,
    context: ParamContext,
) -> tuple[ResolvedValue, ParamDecision | None]:
    # Tier 1 — the goal states it outright. No choice exists.
    override = next((o for o in context.goal.constraints.params if o.name == param.name), None)
    if override is not None and override.by == "model":
        # **The AI's value is the AI's** (#463): tier 4, source model, flagged; what the ladder
        # gives without it is kept beside it when a rule decided that.
        others = [o for o in context.goal.constraints.params if o is not override]
        without = context.goal.model_copy(update={"constraints": context.goal.constraints
                                                  .model_copy(update={"params": others})})
        ruled, _ = _resolve_param(param, replace(context, goal=without))
        because = f"; because {override.because}" if override.because else ""
        return ResolvedValue(
            value=override.value,
            tier=Tier.AMBIGUOUS,
            source=ValueSource.MODEL,
            reason=f"the AI set {param.name} to {override.value}{because}",
            overrode=(Overrode(rule=ruled.reason, value=ruled.value, cite=ruled.axis_reason)
                      if ruled.tier is Tier.DATA_PROFILED
                      or any(p.contradicted for p in ruled.premise) else None),
        ), ParamDecision(
            # Recorded where it is made, as the router records the AI's tools: a value the AI set
            # that no decision names is one nobody can count or review from the file.
            key=f"{context.node_id}.{param.name}",
            subject=param.name,
            chosen=override.value,
            reason=f"the AI set {param.name} to {override.value}{because}",
            resolved_by="model",
            model_override=override.value,
            model_override_by="builder-agent",
        )
    if override is not None:
        return ResolvedValue(
            value=override.value,
            tier=Tier.STRUCTURAL,
            source=ValueSource.SAID,
            reason=f"specified in the goal as {param.name}",
        ), None

    # A tie under `hit: unique`: the rows disagree, so neither the rule nor a default
    # decides; the question is asked with every value the rows give (#461).
    ties = context.rules.ties_for(
        context.roles, param.name, context.premises, implementation=context.implementation
    )
    if ties:
        return _ask(param, context, _once(pin.value for pin in ties), tied=True)

    # Tier 3 — a declared rule matches the measured profile.
    pin = context.rules.value_for(
        context.roles, param.name, context.premises, implementation=context.implementation
    )
    if pin is not None:
        return ResolvedValue(
            value=pin.value,
            tier=pin.tier(),
            # No trailing colon when the row has nothing of its own to add. A row may be
            # justified entirely by its block (a one-row rule often is), and `MD0301` allows
            # that — but "rule param:strandedness: " reads as a truncation rather than as an
            # absence, which is half of what A78 was.
            reason=pin.reason_line(),
            # The facts the row read, so a reader of `pipeline.yml` can check the premise
            # tier 3 asks them to check. A108.
            premise=pin.premise,
            # The block's methodology, kept apart from the row's choice. One field carried
            # both and printed the axis citation as the row's reason. A79, A107.
            axis_reason=pin.axis_because(),
            # Provenance arrives *with* the value rather than beside it. It was two
            # lookups on the table a caller had to remember to make, which is how the
            # other consumer of the same table forgot both. Audit A15, A22.
            from_layer=pin.from_layer,
            displaced_layer=pin.displaced_layer,
        ), None

    # Deferred: perhaps decided at run time. Nobody is asked yet; the next pass decides it in
    # the run or asks, once (final review).
    if (context.implementation, param.name) in context.deferring and not (
            context.at_run or {}).get(param.name):
        return ResolvedValue(
            value=None, tier=Tier.AMBIGUOUS,
            reason="not yet settled: it may be decided in the run",
        ), None

    # Decided at run time (#217): the rule waits on a fact the pipeline measures, and is
    # compiled into a lookup over it. Between tier 3 and tier 2, because it *is* the rule,
    # decided later; the lower tiers become its fallback.
    need = (context.at_run or {}).get(param.name)
    if need is not None:
        decided = _at_run(param, context, need)
        if decided is not None:
            return decided

    # A rule decides this setting but cannot apply: a fact its rows test is unknown. That is a
    # question, not a default (invariant 4), exactly as the router treats a tool. After the
    # run-time branch, so a rule the pipeline can still decide from a measured fact stays one.
    unapplied = context.rules.unapplied_value(
        context.roles, param.name, context.premises, implementation=context.implementation
    )
    if unapplied is not None:
        decision, unknown = unapplied
        # The contract's default (or the tool's own value, `None`) comes first, so a resolver
        # that only flags (no model, condition B) writes what the contract would have, never a
        # rule's value nobody chose. A `None` among the candidates also marks the domain open:
        # the rule's rows suggest values, they are not the setting's legal values (review I1).
        values = _once(row.then for row in decision.rows if not isinstance(row.then, FactRef))
        first = [param.default] if param.default is not None else [None]
        return _ask(param, context, _once([*first, *values, None]), unknown=unknown)

    # Tier 2 — a documented default exists for this context.
    if param.default is not None:
        # The *document*, and the layer that wrote it. Both were missing: the reason was
        # `contract default for {name}`, which names the field it is explaining rather than
        # justifying it, and `from_layer` stayed null even when an overlay supplied the
        # value — so a laboratory raising featureCounts' `-Q` from 0 to 30, discarding every
        # read below mapping quality 30, produced a byte-identical justification. A76, A128.
        return ResolvedValue(
            value=param.default,
            tier=Tier.CONVENTION,
            reason=param.because or "the contract declares this default and states no reason",
            from_layer=context.from_layer,
        ), None

    # Tier 4 — nothing decided it. Ask the port, record it, flag it.
    # Tier 2 already returned when a default existed, so there is exactly one candidate and
    # it is None. Real alternatives arrive with the rule-tables spec, which gives a parameter
    # a declared domain to draw them from.
    return _ask(param, context, [None])


IF_NO_ROW = "if_no_row"
"""The subject prefix of a run-time setting's fallback question: `<step>.if_no_row.<setting>`."""

_SAID = {
    AtRunSource.CELL: "from the samplesheet",
    AtRunSource.MEASURED: "measured in the pipeline",
    AtRunSource.CELL_OR_MEASURED: "from the samplesheet, measured in the run where left blank",
    AtRunSource.FOLDED: "folded over the study in the run",
}


def _at_run_reason(lookup: AtRun) -> str:
    facts = "; ".join(
        f"{f.measurement} {_SAID[f.source]}" + (f" by {f.measured_by}" if f.measured_by else "")
        for f in lookup.facts)
    otherwise = {
        AtRunFallback.TOOL: "the tool's own value",
        AtRunFallback.STOP: "the run stops and names the sample",
        AtRunFallback.QUESTION: "a question still open",
    }.get(lookup.fallback_is, str(lookup.fallback))
    return (f"decided at run time by rule {lookup.rule} from {facts}; where no "
            f"row applies, {otherwise}")


def _at_run(
    param: Param, context: ParamContext, need: "at_run.Needed"
) -> tuple[ResolvedValue, ParamDecision | None] | None:
    """The setting as a lookup over facts from the run, or `None` when its rows cannot be one."""
    rows = at_run.rows_of(need.decision, set(need.facts), context.premises, context.rules,
                          context.measurements)
    if rows is None:
        return None

    def ask():
        # Its own question, beside the setting's (Task 5 review): answering what a sample no
        # row covers gets never replaces the lookup with one value for every sample.
        asked, decision = _ask(param, context, [None], subject=f"{IF_NO_ROW}.{param.name}")
        return asked.value, asked.reason, decision

    fallback, why, kind, decision = at_run.fallback_of(param, ask)
    # Named once the graph exists (`_name_the_measurers`): the router picks the steps.
    pending = {f: f"{outputs.MEASURE_PREFIX}pending@0.0.0" for f in need.facts}
    lookup = at_run.lookup(need, rows, pending, fallback, why).model_copy(
        update={"fallback_is": kind})
    return ResolvedValue(
        value=fallback,
        tier=Tier.DATA_PROFILED,
        source=ValueSource.RESOLVER,
        reason=_at_run_reason(lookup),
        premise=[PremiseRecord(id=f, value=None, origin=PremiseOrigin.UNMEASURED,
                               by=pending[f] if need.source(f) not in (
                                   AtRunSource.CELL, AtRunSource.FOLDED) else None)
                 for f in need.facts],
        axis_reason=need.decision.because or "",
        at_run=lookup,
    ), decision


def _once(values) -> list:
    """Values in order, each once: two rows giving the same value offer one choice."""
    seen: list = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


def _ask(
    param: Param, context: ParamContext, candidates: list, subject: str | None = None, *,
    tied: bool = False, unknown: list | None = None,
) -> tuple[ResolvedValue, ParamDecision | None]:
    """Tier 4: ask the port with these candidates, record the answer, and flag it. `subject`:
    a question about the setting other than its value, such as its run-time fallback."""
    ambiguity = ParamAsked(
        node_id=context.node_id,
        subject=subject or param.name,
        candidates=candidates,
        tier_hint=param.tier_hint,
    )
    resolution = context.resolver.resolve(ambiguity)
    if None not in candidates and resolution.value not in candidates:
        # A tie's values are a closed set (#461): an answer outside it is forged or stale,
        # so it is dropped and the question stays open and flagged, as `router._choose` does.
        resolution = resolution.model_copy(update={"value": None})
    # **This site trusts the answer unless the candidates are closed, and the asymmetry is
    # deliberate.** A tie's values are closed (#461); any list holding `None` is open (no rule,
    # or a rule whose rows could not apply). `router._choose` and `_source_for` fall back when a
    # resolver names something that is not a candidate, because there the candidates are a
    # closed set drawn from the registry — a non-candidate answer is either forged or stale.
    # A parameter has no declared domain yet: its candidate list holds `None`, so
    # "not a candidate" would mean "any answer at all", and falling back would make tier 4
    # unable to answer anything. Plan 2 Task 11 gives a `Param` its legal values, and this
    # site becomes symmetric with the other two on the day it does. A33.
    # A54 said the decision must carry the evidence behind a `source: HUMAN`, and that is
    # still right. A56 is that the evidence was taken *from the claim*: `human_override` was
    # written as `resolution.value` whenever the resolver said `HUMAN`, so a resolver both
    # cleared its own tier-4 review and produced the proof `MD0220` checks against.
    #
    # `HUMAN` is unlike `confidence` and `reason`, which are claims a resolver is entitled to
    # make about its own work. This one asserts that *somebody else* — a person — answered,
    # and it is what moves the value out of `needs_review()`. So it is honoured only where a
    # record the caller supplied says a person really did answer this question, with this
    # value. `ReplayResolver` replaying a real override satisfies that; a model asserting it
    # does not. Invariant 6 is what would otherwise break, and Plan 2 wires a model here.
    #
    # A false claim is **demoted, not refused**. The property invariant 6 asks for is that
    # tier 4 stays flagged, and demoting restores exactly that. Raising would let a broken or
    # hostile adapter halt a laboratory's build instead — a denial of service in exchange for
    # a guarantee demotion already gives.
    # A person's *tool* (a pin in `goal.constraints.producers`) never reaches here: the router
    # honours it before the resolver is asked, and the goal itself is its evidence.
    override = context.backed.get(ambiguity.key())
    honoured = resolution.how is ValueSource.HUMAN and override == resolution.value
    decision = ParamDecision(
        key=ambiguity.key(),
        subject=param.name,
        candidates=ambiguity.candidates,
        chosen=resolution.value,
        reason=resolution.why,
        confidence=resolution.confidence,
        resolved_by=resolution.by,
        human_override=resolution.value if honoured else None,
        tied=tied,
        unknown=list(unknown or []),
    )
    # **Tier 4 stays tier 4 when a human answers it.** Collapsing an override to tier 1
    # would read as "no choice existed", which is what a *goal pin* means and is exactly
    # what this did not happen. Resolution met a real ambiguity and could not settle it;
    # somebody settled it afterwards, and a reviewer reading a curated pipeline needs to
    # see that it contains a question rather than that it contains none.
    #
    # What clears is the review, not the tier: `needs_review()` skips a value whose source
    # is HUMAN and `overrides()` lists it instead. Invariant 6 says tier 4 is always
    # *flagged*; it does not say the flag can never be answered.
    return ResolvedValue(
        value=resolution.value,
        tier=Tier.AMBIGUOUS,
        # Not `resolution.how`: see the note above. An unbacked `HUMAN` becomes `RESOLVER`,
        # which is what keeps the value in `needs_review()`.
        source=ValueSource.HUMAN if honoured else ValueSource.RESOLVER,
        reason=resolution.why,
    ), decision


def _declared_types(goal: Goal, vocabulary: Vocabulary) -> None:
    """Every type a goal names must be one some layer declared.

    Closing A29 is a side effect of doing the obvious thing — a closed vocabulary rather
    than another blocklist. An undeclared type in a goal was already a user error worth a
    clear message; nothing had ever asked.
    """
    named = (
        [held.type_id for held in goal.have]
        + list(goal.want)
        + [required.type_id for required in goal.constraints.required_states]
        + [pin.site.type_id for pin in goal.constraints.producers]
    )
    for type_id in named:
        if type_id not in vocabulary.types:
            raise UnknownTypeError(
                f"{type_id!r} is not a declared type.\n"
                f"  Declared: {', '.join(sorted(vocabulary.types)) or '(none)'}\n"
                f"  A goal names types, not files: declare one in "
                f"<layer>/vocabularies/<type_id>.yml, or correct the goal."
            )
    for required in goal.constraints.required_states:
        # States too: `required_states` was where a sentence of clinical notes reached a
        # bundle as a *key*, and a state that no type declares is a goal asking for
        # something no contract can satisfy.
        vocabulary.validate(required.type_id, required.states)
    for pin in goal.constraints.producers:
        # A person's pin names a site; held to the vocabulary like every type a goal names.
        vocabulary.validate(pin.site.type_id, pin.site.states)


def inert_pins(ir: PipelineIR, pins: Sequence[ProducerPin]) -> list[ProducerPin]:
    """The person's pins that applied nowhere in `ir` — its tool fills no step at the pin's site.

    A pin is inert when its tool is not a candidate there (the registry dropped it) or its site
    is asked nowhere (a typed state). The router passes over such a pin, so a caller must say
    so: a person's choice that quietly did nothing is the silent guess this product exists to
    remove (§14.3 of the consultant build; final review of 3c run 1). `ir` must be fresh from
    `resolve()`: a node's `site` is carried in memory, not in a dump.
    """
    placed = {(node.site, node.contract_id) for node in ir.nodes if node.site is not None}
    return [pin for pin in pins if (pin.site, pin.contract) not in placed]


def _refused(why: str) -> ValueError:
    return ValueError(coded(
        "MD0339", f"each sample's tool cannot be chosen per sample: {why}. Say the fact is one "
        "value for the study, or choose the tool — `mendel explain MD0339`."))


def _downstream(ir: PipelineIR, start: str) -> set[str]:
    found, todo = {start}, [start]
    while todo:
        here = todo.pop()
        for edge in ir.edges:
            if edge.from_node == here and edge.to_node not in found:
                found.add(edge.to_node)
                todo.append(edge.to_node)
    return found


def _ordered(routes: Sequence[PipelineIR], nodes: Mapping[str, IRNode],
             edges: Sequence[IREdge]) -> list[IRNode]:
    """Every node after what feeds it; among those ready, the first route's order first."""
    rank = {}
    for r, ir in enumerate(routes):
        for n, node in enumerate(ir.nodes):
            rank.setdefault(node.id, (r, n))
    feeds = {i: {e.from_node for e in edges if e.to_node == i} for i in nodes}
    done: list[str] = []
    while len(done) < len(nodes):
        ready = [i for i in nodes if i not in done and feeds[i] <= set(done)]
        done.append(min(ready, key=rank.__getitem__))
    return [nodes[i] for i in done]


def _fallback(point: "at_run.BranchPoint", node_id: str, resolver: AmbiguityResolver,
              backed: Mapping[str, object]) -> tuple[object, AtRunFallback, str, ParamDecision]:
    """Which tool takes a sample no row covers, its fact undetermined included: asked once
    at build time. A tool, or `AT_RUN_STOP`: the run stops and names the sample."""
    # The stop first (final review I2): a resolver that only flags takes it, so a sample no row
    # covers stops the run until somebody chooses a tool for it, as a setting's fallback does.
    candidates = [at_run.AT_RUN_STOP, *point.outcomes]
    ambiguity = ParamAsked(node_id=node_id, subject=f"{IF_NO_ROW}.{point.decision.key()}",
                           candidates=candidates)
    resolution = resolver.resolve(ambiguity)
    value = resolution.value if resolution.value in candidates else None
    honoured = (resolution.how is ValueSource.HUMAN
                and backed.get(ambiguity.key()) == value)
    decision = ParamDecision(
        key=ambiguity.key(), subject=ambiguity.subject, candidates=candidates, chosen=value,
        reason=resolution.why, confidence=resolution.confidence, resolved_by=resolution.by,
        human_override=value if honoured else None)
    if value == at_run.AT_RUN_STOP:
        return None, AtRunFallback.STOP, resolution.why, decision
    if value is None:
        return None, AtRunFallback.QUESTION, resolution.why, decision
    return value, AtRunFallback.VALUE, resolution.why, decision


def _merged(point: "at_run.BranchPoint", routes: Sequence[PipelineIR], registry: Registry,
            measurements: MeasurementRegistry, goal: Goal, resolver: AmbiguityResolver,
            backed: Mapping[str, object]) -> PipelineIR:
    """One pipeline from one route per tool (#466): a step on every route is shared, any other
    is guarded by the rows that send samples its way.

    Refused (MD0339) when the routes cannot be told apart per sample: a step that carries the
    samples differs before the choice, a shared step is fed differently by anything but the
    branches, the branches rejoin at different types, or the fact does not ride on the chosen
    step's own input."""
    tools = point.outcomes
    sample_types = {measurements.get(f).describes for f in point.facts}
    seen: dict[str, list[tuple[int, IRNode]]] = {}
    for r, ir in enumerate(routes):
        for node in ir.nodes:
            seen.setdefault(node.id, []).append((r, node))
    for node_id, copies in seen.items():
        if len({node.model_dump_json(exclude={"presence"}) for _, node in copies}) > 1:
            raise _refused(f"{node_id} differs between the routes")
    shared = {i for i, copies in seen.items() if len(copies) == len(routes)}
    for r, ir in enumerate(routes):
        chosen = next((n.id for n in ir.nodes if n.contract_id == tools[r]), None)
        if chosen is None:
            raise _refused(f"{tools[r]} is not on its own route")
        lineage = at_run._lineage(ir, registry, goal)
        root = at_run._root(ir, registry, chosen)
        for fact in point.facts:
            if not at_run._reaches(fact, chosen, lineage, measurements, root):
                raise _refused(f"{fact} does not describe {chosen}'s own input")
        after = _downstream(ir, chosen)
        for node in ir.nodes:
            if node.id in shared or node.id in after:
                continue
            if lineage.get(node.id, set()) & sample_types:
                raise _refused(f"{node.id} carries the samples and is not on every route")
    # A shared step's input fed differently on two routes must be fed by the branches, all
    # with one type and states: that is where they rejoin.
    for node_id in sorted(shared):
        ports: dict[str, set[tuple]] = {}
        for ir in routes:
            for e in ir.edges:
                if e.to_node == node_id:
                    ports.setdefault(e.to_port, set()).add(
                        (e.from_node, e.from_port, e.type_id, e.states))
        for port, sources in sorted(ports.items()):
            if len(sources) == 1:
                continue
            if any(s[0] in shared for s in sources) or len({s[2:] for s in sources}) > 1:
                raise _refused(f"the routes do not rejoin at {node_id}'s {port}")
    edges: list[IREdge] = []
    known: set[str] = set()
    for ir in routes:
        for edge in ir.edges:
            if (key := edge.model_dump_json()) not in known:
                known.add(key)
                edges.append(edge)
    first = next(n for n in routes[0].nodes if n.contract_id == tools[0])
    fallback, kind, why, asked = _fallback(point, first.id, resolver, backed)
    measuring = {m.measurement: m.measured_at for r in routes for m in r.meta_at_run}
    by_contract = {n.id: n.contract_id for r in routes for n in r.nodes}
    unmeasured = [f for f in point.facts
                  if point.source(f) is not AtRunSource.CELL and f not in measuring]
    if unmeasured:
        raise _refused(f"nothing in the run can measure {', '.join(unmeasured)}")
    lookup = AtRun(
        facts=[AtRunFact(measurement=f, meta_key=f, source=point.source(f),
                         measured_by=(by_contract[measuring[f]]
                                      if point.source(f) is not AtRunSource.CELL else None))
               for f in point.facts],
        rule=point.decision.key(), rows=list(point.rows), fallback=fallback,
        fallback_reason=why or "asked once, at build time", fallback_is=kind)
    nodes: dict[str, IRNode] = {}
    for node_id, copies in seen.items():
        node = copies[0][1].model_copy(deep=True)
        if node_id not in shared:
            takes = sorted({tools[r] for r, _ in copies})
            node.guard = Guard(lookup=lookup, takes=takes)
        nodes[node_id] = node
    merged = routes[0].model_copy(deep=True)
    merged.nodes = _ordered(routes, nodes, edges)
    order = {n.id: k for k, n in enumerate(merged.nodes)}
    merged.edges = sorted(edges, key=lambda e: order[e.to_node])
    decisions: dict[str, DecisionRecord] = {}
    for ir in routes:
        for decision in ir.decisions:
            decisions.setdefault(decision.key, decision)
    merged.decisions = [*decisions.values(), asked]
    merged.meta_at_run = list({m.measurement: m for r in routes
                               for m in r.meta_at_run}.values())
    merged.confirms = list({c.measurement: c for r in routes for c in r.confirms}.values())
    return merged


def _check_units(goal: Goal, vocabulary: Vocabulary) -> None:
    """Only an input the goal has, one item per sample, may span several rows (MD0340)."""
    have = {given.type_id for given in goal.have}
    per_sample = {t for t in have if Grain(vocabulary.grains.get(t, Grain.SAMPLE))
                  is Grain.SAMPLE}
    for type_id in goal.constraints.units:
        grain = vocabulary.grains.get(type_id, Grain.SAMPLE)
        # Another per-sample input would be read once per lane (final review I3).
        if type_id not in have or Grain(grain) is not Grain.SAMPLE or per_sample - {type_id}:
            raise ValueError(coded(
                "MD0340", f"{type_id} cannot span several rows per sample: only an input the "
                "goal has, with one item per sample, can — `mendel explain MD0340`."))


def _check_tables(goal: Goal, vocabulary: Vocabulary) -> None:
    """Only an input the goal has, one item for the study, may be a table of several (MD0347)."""
    have = {given.type_id for given in goal.have}
    for type_id in goal.constraints.tables:
        grain = Grain(vocabulary.grains.get(type_id, Grain.SAMPLE))
        if type_id not in have or grain is not Grain.STUDY:
            raise ValueError(coded(
                "MD0347", f"{type_id} cannot be a table of several items: only an input the "
                "goal has, with one item for the study, can — `mendel explain MD0347`."))


def _with_units(ir: PipelineIR, goal: Goal, registry: Registry) -> PipelineIR:
    """Each input whose rows may repeat a sample gets its merging step, between the input and
    everything that read it (#466). Without `units`, the pipeline is untouched."""
    for type_id in goal.constraints.units:
        mergers = sorted(
            (c for c in registry.all() if "merging" in c.roles
             and any(p.type_id == type_id for p in c.consumes)
             and any(p.type_id == type_id for p in c.produces)),
            key=lambda c: (-c.priority, c.id))
        if not mergers:
            raise ValueError(coded(
                "MD0341", f"{type_id} may span several rows per sample, and nothing in the "
                "registry merges it — `mendel explain MD0341`."))
        merger = mergers[0]
        node_id = f"merge_{type_id.replace('.', '_').replace('-', '_')}"
        fed = {(e.to_node, e.to_port) for e in ir.edges}
        readers = []
        for node in ir.nodes:
            contract = registry.get(node.contract_id)
            off = {r.port for r in node.inputs if r.state is InputState.OFF}
            for port in contract.consumes:
                if port.name in off or (node.id, port.name) in fed:
                    continue
                if node.entry_type(port.name, port.type_id) == type_id:
                    readers.append((node.id, port.name))
        if not readers:
            continue
        states = next((frozenset(g.states) for g in goal.have if g.type_id == type_id),
                      frozenset())
        out = next(p for p in merger.produces if p.type_id == type_id)
        merge = IRNode(
            id=node_id, contract_id=merger.id,
            selection=ResolvedValue(
                value=merger.id, tier=Tier.CONVENTION,
                reason=(f"uncontested — {merger.id} merges {type_id}" if len(mergers) == 1
                        else f"registry priority {merger.priority}, over "
                             f"{', '.join(c.id for c in mergers[1:])}")),
            presence=ResolvedValue(
                value=None, tier=Tier.STRUCTURAL,
                reason=f"a sample may span several rows of {type_id}: its rows are merged "
                       "before anything reads it"),
        )
        first = min(n for n, node in enumerate(ir.nodes) if node.id in {r[0] for r in readers})
        ir.nodes.insert(first, merge)
        ir.edges.extend(IREdge(from_node=node_id, from_port=out.name, to_node=node,
                               to_port=port, type_id=type_id, states=states)
                        for node, port in readers)
        order = {n.id: k for k, n in enumerate(ir.nodes)}
        ir.edges.sort(key=lambda e: order[e.to_node])
    return ir


def _by_priority(contracts) -> list:
    return sorted(contracts, key=lambda c: (-c.priority, c.id))


def _splitting(node: IRNode, goal: Goal, registry: Registry, vocabulary: Vocabulary,
               ir: PipelineIR):
    """The splitter and mergers for a step that can run on parts, or None where a split is not
    plainly safe (stage 6): the step's only per-sample input is its `parts` port, it takes every
    sample, and the registry splits that input and merges each output something reads."""
    contract = registry.get(node.contract_id)
    off = {r.port for r in node.inputs if r.state is InputState.OFF}
    fed = {e.to_port: e for e in ir.edges if e.to_node == node.id}
    have = {g.type_id for g in goal.have}
    on_parts = [p for p in contract.consumes if p.parts and p.name not in off]
    if len(on_parts) != 1 or node.guard is not None:
        return None
    (port,) = on_parts
    type_id = fed[port.name].type_id if port.name in fed \
        else node.entry_type(port.name, port.type_id)
    for other in contract.consumes:
        if other is port or other.name in off or other.grain is Grain.STUDY:
            continue
        other_type = fed[other.name].type_id if other.name in fed \
            else node.entry_type(other.name, other.type_id)
        if other.name not in fed and other_type not in have:
            continue  # not read in this pipeline
        if Grain(vocabulary.grains.get(other_type, Grain.SAMPLE)) is not Grain.STUDY:
            return None
    splitters = _by_priority(
        c for c in registry.all() if "splitting" in c.roles
        and c.consumes and c.consumes[0].type_id == type_id
        and any(o.type_id == type_id and o.fans_out is Grain.PART for o in c.produces))
    if not splitters:
        return None
    read = {e.from_port for e in ir.edges if e.from_node == node.id}
    read |= {o.name for o in contract.produces if o.type_id in goal.want}
    mergers = {}
    for out in (o for o in contract.produces if o.name in sorted(read)):
        found = _by_priority(
            c for c in registry.all() if "merging" in c.roles
            and any(p.type_id == out.type_id and p.many for p in c.consumes)
            and any(p.type_id == out.type_id for p in c.produces))
        if not found:
            return None
        mergers[out.name] = found[0]
    if not mergers:
        return None
    return port, type_id, splitters[0], mergers


def _crossing(ir: PipelineIR, goal: Goal, registry: Registry) -> set[str]:
    """The steps reading a table input, and every step after them (#466)."""
    tables = set(goal.constraints.tables)
    fed = {(e.to_node, e.to_port) for e in ir.edges}
    found = set()
    for node in ir.nodes:
        reads = any((node.id, p.name) not in fed and node.entry_type(p.name, p.type_id) in tables
                    for p in registry.get(node.contract_id).consumes)
        if reads or any(e.to_node == node.id and e.from_node in found for e in ir.edges):
            found.add(node.id)
    return found


def _with_parts(ir: PipelineIR, goal: Goal, registry: Registry,
                vocabulary: Vocabulary) -> PipelineIR:
    """Each step that can run on parts of a sample is split before it and merged after it, by
    default (#466, stage 6). A tool in `constraints.whole` keeps only the record, so the person
    can turn the split back on."""
    crossing = _crossing(ir, goal, registry)
    for node in list(ir.nodes):
        # Parts of two rows' pairs would merge into one (final review 3).
        found = None if node.id in crossing else _splitting(node, goal, registry, vocabulary, ir)
        if found is None:
            continue
        port, type_id, splitter, mergers = found
        merged = ", ".join(f"{m.id} merges its {name}" for name, m in sorted(mergers.items()))
        because = (f"{node.contract_id} can run on parts of {type_id}: {splitter.id} splits "
                   f"each sample, and {merged}")
        on = node.contract_id not in goal.constraints.whole
        node.parts = Parts(on=on, splitter=splitter.id, because=because,
                           mergers=[PartsMerger(port=name, contract=m.id)
                                    for name, m in sorted(mergers.items())])
        if not on:
            continue
        structural = ResolvedValue(value=None, tier=Tier.STRUCTURAL, reason=because)
        split_id = f"split_{node.id}"
        split_out = next(o for o in splitter.produces if o.fans_out is Grain.PART)
        at = ir.nodes.index(node)
        ir.nodes.insert(at, IRNode(
            id=split_id, contract_id=splitter.id, presence=structural,
            selection=ResolvedValue(value=splitter.id, tier=Tier.CONVENTION,
                                    reason=f"registry priority {splitter.priority}")))
        entering = [e for e in ir.edges if (e.to_node, e.to_port) == (node.id, port.name)]
        for edge in entering:
            edge.to_node, edge.to_port = split_id, splitter.consumes[0].name
        ir.edges.append(IREdge(from_node=split_id, from_port=split_out.name, to_node=node.id,
                               to_port=port.name, type_id=type_id,
                               states=entering[0].states if entering else frozenset()))
        after = ir.nodes.index(node) + 1
        for name, merger in sorted(mergers.items(), reverse=True):
            merge_id = f"merge_{node.id}_{name}"
            out = next(o for o in registry.get(node.contract_id).produces if o.name == name)
            into = next(p for p in merger.consumes if p.type_id == out.type_id and p.many)
            made = next(p for p in merger.produces if p.type_id == out.type_id)
            ir.nodes.insert(after, IRNode(
                id=merge_id, contract_id=merger.id, presence=structural,
                selection=ResolvedValue(value=merger.id, tier=Tier.CONVENTION,
                                        reason=f"registry priority {merger.priority}")))
            for edge in ir.edges:
                if (edge.from_node, edge.from_port) == (node.id, name):
                    edge.from_node, edge.from_port = merge_id, made.name
            ir.edges.append(IREdge(from_node=node.id, from_port=name, to_node=merge_id,
                                   to_port=into.name, type_id=out.type_id,
                                   states=frozenset(out.state)))
        order = {n.id: k for k, n in enumerate(ir.nodes)}
        ir.edges.sort(key=lambda e: order[e.to_node])
    return ir
