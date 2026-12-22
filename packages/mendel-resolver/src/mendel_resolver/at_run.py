"""Which settings are decided at run time, and the lookup each compiles into (#217).

A `param` decision is decided at run time when, once every fact known before the build is
substituted, the facts it still needs nobody knew, and each of them:

- describes an input of the goal, so its value can travel on that input's `meta`, and reaches
  the step through its lineage: the step consumes that input, or descends from a step that does;
- comes from the run: a step a pipeline measurer makes measures it (`measure_steps`), or a
  person said it differs between samples (`constraints.varies`), so each sample's samplesheet
  cell carries it (#466), or both.

The resolver resolves once; if any setting is like this, it routes again with the measured facts
added to what is wanted, so the measuring steps join the graph, and records the lookup.
Implementation and presence decisions are never decided at run time here: the graph is fixed
when the pipeline is built, so they stay questions. A decision under `hit: unique` is decided in
the run only when its rows cannot overlap: a tie there has nobody to ask.
"""

from dataclasses import dataclass

from comeni_core.declared.fact_kinds import fact_kind
from comeni_core.declared.inspection import InspectionCatalogue
from comeni_core.declared.measurement import MeasurementRegistry
from comeni_core.declared.registry import Registry
from comeni_core.goal.asked import Goal
from comeni_core.logic.when import ABSENT, PRESENT, matches
from comeni_core.plan.at_run import (
    AtRun,
    AtRunCondition,
    AtRunFact,
    AtRunFallback,
    AtRunOp,
    AtRunRow,
    AtRunSource,
    AtRunStep,
    AtRunTest,
)
from comeni_core.plan.ir import PipelineIR
from comeni_core.plan.tiers import Grain
from comeni_core.spell.routes import Via

from mendel_resolver.cases import _hits, cases, overlapping
from mendel_resolver.measure_steps import steps_for
from mendel_resolver.rules import Derivation, RuleTable
from mendel_resolver.rules.format import Decision, Effect, FactRef, _comparison
from mendel_resolver.rules.table import _visible

AT_RUN_STOP = "!stop"
"""A person's answer to a run-time setting's fallback question: stop the run and name the sample
no row covers (#466). Not a value any setting can take (`!` is outside the substitutable class)."""


def per_task(param) -> bool:
    """Whether a setting can be written per task from its sample's `meta`: an `ext` setting, or a
    sized directive (`memory`, with its unit) (final review; #509). The others have no task to
    read it in, or no unit to say what the number counts."""
    return param.via is Via.EXT or (param.via is Via.DIRECTIVE and param.template is not None)


@dataclass(frozen=True)
class Needed:
    """One setting to decide at run time, and the facts it waits for, sorted."""

    node_id: str
    param: str
    facts: tuple[str, ...]
    decision: Decision
    sources: tuple[AtRunSource, ...]
    """Where each of `facts` comes from in the run, in the same order."""
    folds: tuple[tuple[str, str, str, AtRunSource], ...] = ()
    """Each folded fact among `facts`: `(fact, the fact it folds, how, where that comes from)`."""
    meta: str = "meta"
    """The `meta` the facts travel on in the task (#601): `meta` for the first input, `meta2`
    and on for another tuple input, by nf-core's naming."""

    def source(self, fact: str) -> AtRunSource:
        return self.sources[self.facts.index(fact)]

    def fold(self, fact: str) -> tuple[str, str, str, AtRunSource] | None:
        return next((f for f in self.folds if f[0] == fact), None)

    def measured(self) -> set[str]:
        """The facts a step must measure in the run: measured ones, and the members a fold
        reads where they are measured."""
        found = {f for f, s in zip(self.facts, self.sources, strict=True)
                 if s in (AtRunSource.MEASURED, AtRunSource.CELL_OR_MEASURED)}
        return found | {base for _, base, _, s in self.folds if s is not AtRunSource.CELL}


def _folded(fact: str, derived: dict[str, Derivation]) -> Derivation | None:
    """The derivation folding `fact` over the study from one per-sample measurement (#466)."""
    found = derived.get(fact)
    return found if found is not None and found.aggregate is not None else None


def _lineage(ir: PipelineIR, registry: Registry, goal: Goal) -> dict[str, set[str]]:
    """For each node, the goal's input types it consumes or descends from. In node order, which
    is the route's order: a source always comes before what it feeds."""
    have = {given.type_id for given in goal.have}
    fed = {(edge.to_node, edge.to_port) for edge in ir.edges}
    lineage: dict[str, set[str]] = {}
    for node in ir.nodes:
        contract = registry.get(node.contract_id)
        types: set[str] = set()
        for port in contract.consumes:
            if (node.id, port.name) in fed:
                continue
            types |= {alt.type_id for alt in port.alternatives() if alt.type_id in have}
        for edge in ir.edges:
            if edge.to_node == node.id:
                types |= lineage.get(edge.from_node, set())
        lineage[node.id] = types
    return lineage


def _bases(fact: str, derived: dict[str, Derivation], seen: frozenset = frozenset()) -> set[str]:
    """The measured facts a fact rests on: itself, or what its derivation reads."""
    if fact not in derived or fact in seen:
        return {fact}
    derivation = derived[fact]
    seen = seen | {fact}
    if derivation.source is not None:
        return _bases(derivation.source, derived, seen)
    if derivation.aggregate is not None:
        return {derivation.aggregate.measurement}
    return set().union(*(_bases(k, derived, seen) for row in derivation.rows for k in row.when))


def _read(decision: Decision) -> set[str]:
    return {key for row in decision.rows for key in row.when} | {
        row.then.fact for row in decision.rows if isinstance(row.then, FactRef)
    }


def _source(fact: str, measurable: bool, goal: Goal,
            measurements: MeasurementRegistry) -> AtRunSource | None:
    """Where a fact nobody stated comes from in the run, or `None` when nothing there has it."""
    cell = (fact in goal.constraints.varies and fact in measurements.ids()
            and measurements.scope_of(fact) is Grain.SAMPLE)
    if cell and measurable:
        return AtRunSource.CELL_OR_MEASURED
    if cell:
        return AtRunSource.CELL
    if measurable:
        return AtRunSource.MEASURED
    return None


def _tie_free(decision: Decision, unknown: list[str], visible: dict,
              measurements: MeasurementRegistry, derived: dict[str, Derivation]) -> bool:
    """`hit: first` never ties; `unique` is decided in the run only when no case matches two
    rows, which must be shown, not assumed (an unenumerable fact is not tie-free)."""
    if decision.hit != "unique":
        return True
    found = overlapping(decision, unknown, visible, measurements,
                        {f: d.kind for f, d in derived.items()})
    return found == []


def needed(ir: PipelineIR, registry: Registry, rules: RuleTable, premises: dict,
           measurements: MeasurementRegistry, goal: Goal,
           answered: frozenset[str] = frozenset()) -> list[Needed]:
    """Every setting of `ir` to decide at run time, in node then parameter order.

    `answered`: settings a person has answered (`<node>.<param>`), which stay theirs: a rule
    decided later never displaces a person's answer (Task 6 review)."""
    derived = {d.fact: d for d in rules.derivations}
    lineage = _lineage(ir, registry, goal)
    overridden = {o.name for o in goal.constraints.params}
    found = []
    for node in ir.nodes:
        contract = registry.get(node.contract_id)
        for param in contract.params:
            if param.name in overridden or f"{node.id}.{param.name}" in answered:
                continue
            if not per_task(param):
                continue
            decision = rules.decision_for(contract.roles, param.name, contract.id)
            if decision is None:
                continue
            if rules.value_for(contract.roles, param.name, premises,
                               implementation=contract.id) is not None:
                continue
            visible = _visible(decision, premises)
            # Only what is not known is expanded to what it rests on: a derived fact already
            # computed needs nothing measured. A fold stays itself: the run folds it (#466).
            read = [f for f in _read(decision) if f not in visible]
            bases = set().union(set(), *(
                {f} if _folded(f, derived) else _bases(f, derived) for f in read))
            unknown = sorted(f for f in bases if f not in visible)
            if not unknown:
                continue
            root = _root(ir, registry, node.id)

            def where(fact: str, here: str = node.id, root: str | None = root
                      ) -> AtRunSource | None:
                if not _reaches(fact, here, lineage, measurements, root):
                    return None
                return _source(fact, _measurable(fact, here, lineage, registry,
                                                 measurements), goal, measurements)

            other = _other_slot(ir, registry, node.id, unknown, derived, lineage, measurements)
            if other is not None:
                meta, slot_root = other

                def measured_there(fact: str, here: str = node.id, root: str = slot_root
                                   ) -> AtRunSource | None:
                    if not _reaches(fact, here, lineage, measurements, root):
                        return None
                    came = _source(fact, _measurable(fact, here, lineage, registry,
                                                     measurements), goal, measurements)
                    # A reference's fact comes from measuring it; a samplesheet cell is a sample's.
                    return came if came is AtRunSource.MEASURED else None

                sources = [measured_there(f) for f in unknown]
                if (all(s is not None for s in sources)
                        and _tie_free(decision, unknown, visible, measurements, derived)
                        and rows_of(decision, set(unknown), premises, rules,
                                    measurements) is not None):
                    found.append(Needed(node.id, param.name, tuple(unknown), decision,
                                        tuple(sources), (), meta))
                continue

            sources, folds = [], []
            for f in unknown:
                fold = _folded(f, derived)
                if fold is None:
                    sources.append(where(f))
                    continue
                base = fold.aggregate.measurement
                came = where(base)
                sources.append(None if came is None else AtRunSource.FOLDED)
                if came is not None:
                    folds.append((f, base, fold.aggregate.using, came))
            if any(s is None for s in sources):
                continue
            if not _tie_free(decision, unknown, visible, measurements, derived):
                continue
            if rows_of(decision, set(unknown), premises, rules, measurements) is not None:
                found.append(Needed(node.id, param.name, tuple(unknown), decision,
                                    tuple(sources), tuple(folds)))
    return found


def _reaches(fact: str, node_id: str, lineage: dict[str, set[str]],
             measurements: MeasurementRegistry, root: str | None) -> bool:
    """The fact describes the input whose `meta` the step reads: the one behind its first
    input, as nf-core passes `meta` along (Task 5 review: an input reaching the step some other
    way, as a genome reaches an aligner through its index, carries no `meta` to it)."""
    if fact not in measurements.ids():
        return False
    describes = measurements.get(fact).describes
    return (describes is not None and describes in lineage.get(node_id, set())
            and describes == root)


def _other_slot(ir: PipelineIR, registry: Registry, node_id: str, facts: list[str],
                derived: dict, lineage: dict[str, set[str]],
                measurements: MeasurementRegistry) -> tuple[str, str] | None:
    """`(meta name, root type)` of the one tuple input after the first whose `meta` every fact
    describes, none of them folded, or `None`: a genome reaching STAR_ALIGN on its index's
    `meta2` (#601). nf-core names a process's tuple inputs' `meta` `meta`, `meta2`, `meta3`."""
    if not facts or any(_folded(f, derived) for f in facts):
        return None
    by_id = {n.id: n for n in ir.nodes}
    node = by_id.get(node_id)
    if node is None:
        return None
    contract = registry.get(node.contract_id)
    first = _root(ir, registry, node_id)
    if any(_reaches(f, node_id, lineage, measurements, first) for f in facts):
        return None
    for k, slot in enumerate(contract.nf_inputs[1:], start=1):
        if not slot.ports:
            continue
        edge = next((e for e in ir.edges if e.to_node == node_id and e.to_port == slot.ports[0]),
                    None)
        if edge is None:
            port = next((p for p in contract.consumes if p.name == slot.ports[0]), None)
            root = node.entry_type(port.name, port.type_id) if port is not None else None
        else:
            root = _root(ir, registry, edge.from_node)
        if root is not None and all(_reaches(f, node_id, lineage, measurements, root)
                                    for f in facts):
            return f"meta{k + 1}", root
    return None


def _root(ir: PipelineIR, registry: Registry, node_id: str) -> str | None:
    """The goal input type behind a step's first input, following first inputs upstream, as the
    emitter's `_meta_root` follows them; `None` when it cannot be told."""
    by_id = {n.id: n for n in ir.nodes}
    seen: set[str] = set()
    while node_id not in seen and node_id in by_id:
        seen.add(node_id)
        node = by_id[node_id]
        contract = registry.get(node.contract_id)
        ports = (contract.nf_inputs[0].ports if contract.nf_inputs
                 else [p.name for p in contract.consumes][:1])
        if not ports:
            return None
        edge = next((e for e in ir.edges if e.to_node == node_id and e.to_port == ports[0]),
                    None)
        if edge is None:
            port = next((p for p in contract.consumes if p.name == ports[0]), None)
            if port is None:
                return None
            return node.entry_type(port.name, port.type_id)
        node_id = edge.from_node
    return None


def _measurable(fact: str, node_id: str, lineage: dict[str, set[str]], registry: Registry,
                measurements: MeasurementRegistry) -> bool:
    if fact not in measurements.ids():
        return False
    describes = measurements.get(fact).describes
    return (describes is not None and describes in lineage.get(node_id, set())
            and bool(registry.producers_of(f"measurement.{fact}", frozenset())))


def _spelled(expected) -> tuple[AtRunTest, list]:
    """A row's expectation on one fact, in the closed tests."""
    if expected == ABSENT:
        return AtRunTest.ABSENT, []
    if expected == PRESENT:
        return AtRunTest.PRESENT, []
    if isinstance(expected, dict):
        if "not" in expected:
            return AtRunTest.NE, [expected["not"]]
        return AtRunTest.IN, list(expected["in"])
    comparison = _comparison(expected)
    if comparison is not None:
        symbol, literal = comparison
        return AtRunTest(symbol), [literal]
    return AtRunTest.EQ, [expected]


def rows_of(decision: Decision, facts: set[str], premises: dict, rules: RuleTable,
            measurements: MeasurementRegistry) -> list[AtRunRow] | None:
    """The decision's rows with every known fact substituted and a condition kept on each of
    `facts`, or `None` when a row reads something neither known nor among `facts` (a derived
    fact in `when`, say): such a setting falls to a lower tier instead."""
    derived = {d.fact: d for d in rules.derivations}
    visible = _visible(decision, premises)
    rows = []
    for row in decision.rows:
        conditions, keep = [], True
        for key, expected in row.when.items():
            if key in facts:
                test, operand = _spelled(expected)
                conditions.append(AtRunCondition(fact=key, test=test, operand=operand))
            elif key in visible:
                if not matches({key: expected}, visible):
                    keep = False
                    break
            else:
                return None
        if not keep:
            continue
        conditions.sort(key=lambda c: c.fact)
        then = row.then
        if isinstance(then, FactRef):
            if then.fact in facts:
                kind = measurements.get(then.fact).kind
                rows.append(AtRunRow(when=conditions, takes=then.fact,
                                     integer=fact_kind(kind).whole))
            elif then.fact in derived and derived[then.fact].source in facts \
                    and derived[then.fact].transform:
                chain = derived[then.fact]
                rows.append(AtRunRow(
                    when=conditions, takes=chain.source,
                    transform=[AtRunStep(op=AtRunOp(s.op), by=s.by) for s in chain.transform],
                    integer=chain.kind is not None and fact_kind(chain.kind).whole,
                ))
            elif then.fact in visible:
                rows.append(AtRunRow(when=conditions, then=visible[then.fact].value))
            else:
                return None
        else:
            rows.append(AtRunRow(when=conditions, then=then))
    return rows


def fallback_of(param, ask) -> tuple[object, str, AtRunFallback, object]:
    """What a run-time setting is when no row matches: `(value, why, kind, decision)`.

    A default; else, for a setting the tool can do without, nothing, so the tool's own behaviour
    stands; else the person's answer to `ask()`, which returns `(value, reason)` or
    `(value, reason, decision)`: a value, `AT_RUN_STOP` to stop the run naming the sample, or
    nothing yet, an open question (#466)."""
    from comeni_core.spell.routes import OMITTABLE

    if param.default is not None:
        return param.default, param.because or "the contract's default", AtRunFallback.VALUE, None
    if param.via in OMITTABLE:
        return (None, "left to the tool: without a value it uses its own", AtRunFallback.TOOL,
                None)
    value, why, *rest = ask()
    decision = rest[0] if rest else None
    if value == AT_RUN_STOP:
        return None, why, AtRunFallback.STOP, decision
    return value, why, AtRunFallback.VALUE if value is not None else AtRunFallback.QUESTION, \
        decision


def lookup(need: Needed, rows: list[AtRunRow], measured_by: dict[str, str], fallback,
           fallback_reason: str) -> AtRun:
    """`measured_by`: the step measuring each measured fact, by fact."""
    return AtRun(
        facts=[_fact(need, f, measured_by) for f in need.facts],
        rule=need.decision.key(),
        rows=rows,
        fallback=fallback,
        fallback_reason=fallback_reason,
        meta=need.meta,
    )


def _fact(need: Needed, fact: str, measured_by: dict[str, str]) -> AtRunFact:
    fold = need.fold(fact)
    if fold is not None:
        return AtRunFact(measurement=fact, meta_key=fact, source=AtRunSource.FOLDED,
                         folds=fold[1], using=fold[2])
    source = need.source(fact)
    return AtRunFact(measurement=fact, meta_key=fact, source=source,
                     measured_by=measured_by.get(fact) if source is not AtRunSource.CELL
                     else None)


@dataclass(frozen=True)
class Estimate:
    """A `head` fact a build decision used, and which decisions."""

    fact: str
    value: object
    used_by: tuple[str, ...]


def estimates(ir: PipelineIR, registry: Registry, goal: Goal,
              catalogue: InspectionCatalogue | None = None) -> list[Estimate]:
    """Every fact read from part of the data (`coverage: head`) that a selection or a setting
    of `ir` rested on, where a pipeline measurer of our code can read it in full from an input
    the goal has. Sorted by fact (#465).

    Only `by: code` measurers: a fact the server measured is one our code measures, and the
    same code over all the data is the confirmation. A person's statement is not an estimate
    and is never re-measured."""
    if catalogue is None:
        return []
    have = {given.type_id for given in goal.have}
    # Our code's steps only, by the format each reads: a tool's parser confirms nothing the
    # server estimated (Task 8 review).
    measurable = {
        measurer.measures
        for step in steps_for(catalogue, registry)
        if step.format is not None and set(step.format.reads) & have
        for measurer in step.measurers
    }
    used: dict[str, tuple[object, set[str]]] = {}

    def note(premises, where: str) -> None:
        for premise in premises:
            if premise.coverage == "head" and premise.id in measurable:
                used.setdefault(premise.id, (premise.value, set()))[1].add(where)

    for node in ir.nodes:
        note(node.selection.premise, f"selection:{node.id}")
        for binding in node.params:
            note(binding.value.premise, f"setting:{node.id}.{binding.name}")
    return [Estimate(fact, value, tuple(sorted(where)))
            for fact, (value, where) in sorted(used.items())]


def deferrable(registry: Registry, rules: RuleTable, premises: dict,
               measurements: MeasurementRegistry, goal: Goal,
               answered: frozenset[str] = frozenset()) -> frozenset[tuple[str, str]]:
    """`(contract id, param)` for every setting that may be decided at run time, judged before
    any route exists: its rule waits only on facts that describe an input of the goal and that
    the run has, measured by a pipeline measurer or carried by the samplesheet because they vary
    (#466). The first pass asks nobody about these; the pass that follows either decides them at
    run time or asks, once (final review)."""
    have = {given.type_id for given in goal.have}
    derived = {d.fact: d for d in rules.derivations}
    overridden = {o.name for o in goal.constraints.params}
    found = set()
    for contract in registry.all():
        for param in contract.params:
            if param.name in overridden or not per_task(param):
                continue
            decision = rules.decision_for(contract.roles, param.name, contract.id)
            if decision is None:
                continue
            if rules.value_for(contract.roles, param.name, premises,
                               implementation=contract.id) is not None:
                continue
            visible = _visible(decision, premises)
            bases = set().union(set(), *(_bases(f, derived) for f in _read(decision)
                                         if f not in visible))
            unknown = sorted(f for f in bases if f not in visible)
            if unknown and all(
                f in measurements.ids() and measurements.get(f).describes in have
                and _source(f, bool(registry.producers_of(f"measurement.{f}", frozenset())),
                            goal, measurements) is not None
                for f in unknown
            ) and _tie_free(decision, unknown, visible, measurements, derived):
                found.add((contract.id, param.name))
    return frozenset(found)


@dataclass(frozen=True)
class BranchPoint:
    """A tool chosen per sample (#466, stage 4): an `implementation` decision whose rows wait
    only on facts a person said differ between samples, each carried by the samplesheet (and
    measured where its cell is blank)."""

    decision: Decision
    facts: tuple[str, ...]
    """The facts its rows read that nobody stated, sorted."""
    sources: tuple[AtRunSource, ...]
    """Where each of `facts` comes from in the run, in the same order."""
    rows: tuple[AtRunRow, ...]
    """The decision's rows with known facts substituted; each `then` is a tool."""
    outcomes: tuple[str, ...]
    """Each tool some case of `facts` reaches, in row order: the routes the build makes."""

    def source(self, fact: str) -> AtRunSource:
        return self.sources[self.facts.index(fact)]


def branch_points(registry: Registry, rules: RuleTable, premises: dict,
                  measurements: MeasurementRegistry, goal: Goal) -> list[BranchPoint]:
    """Every tool choice this goal makes per sample, judged before any route exists, in
    decision order.

    Only a fact a person said varies makes a branch: a fact nobody knows, and nobody said
    differs, stays the question it is today. As for a run-time setting, `hit: unique` branches
    only without overlaps, and every row must be expressible in the closed tests. Rows that
    reach a single tool over every case are no branch: that tool is the answer."""
    derived = {d.fact: d for d in rules.derivations}
    found = []
    for decision in rules.decisions:
        if not any(t.effect is Effect.IMPLEMENTATION for t in decision.targets()):
            continue
        roles = [t.of for t in decision.targets() if t.effect is Effect.IMPLEMENTATION]
        if any(rules.implementation_for(role, premises) is not None for role in roles):
            continue
        visible = _visible(decision, premises)
        read = {key for row in decision.rows for key in row.when}
        unknown = sorted(f for f in read if f not in visible)
        if not unknown or any(f in derived for f in unknown):
            continue
        sources = [
            _source(f, bool(registry.producers_of(f"measurement.{f}", frozenset())), goal,
                    measurements)
            for f in unknown
        ]
        if any(s not in (AtRunSource.CELL, AtRunSource.CELL_OR_MEASURED) for s in sources):
            continue
        if not _tie_free(decision, unknown, visible, measurements, derived):
            continue
        rows = rows_of(decision, set(unknown), premises, rules, measurements)
        if rows is None or any(not isinstance(row.then, str) for row in rows):
            continue
        every = cases(unknown, decision.rows, measurements,
                      {f: d.kind for f, d in derived.items()})
        if every is None:
            continue
        reached = {decision.rows[hits[0]].then for case in every
                   if (hits := _hits(decision, case, visible))}
        outcomes = tuple(dict.fromkeys(row.then for row in rows if row.then in reached))
        if len(outcomes) < 2:
            continue
        # A person's say over the choice stands for every sample (final review C2): a tool they
        # pinned, a role they switched off, a tool they excluded.
        said = {pin.contract for pin in goal.constraints.producers}
        said |= {e.contract for e in goal.constraints.exclusions}
        if said & set(outcomes) or goal.constraints.roles_absent() & set(roles):
            continue
        found.append(BranchPoint(decision, tuple(unknown), tuple(sources), tuple(rows),
                                 outcomes))
    return found
