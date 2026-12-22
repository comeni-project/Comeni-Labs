"""Build the saved Pipeline model from a resolved plan and registry declarations.

Called through Pipeline.of(). Copies the details needed for Nextflow emission
into the artifact: module references, settings, wiring, input channels, and
provenance. The returned model can be emitted without reading the registry.

Complexity: lookup and assembly work is expected O(n) in the combined input
and output size, including expanded ports, settings, metadata, and expressions.
Edges, channel assignments, and profile measurements are indexed once;
measurement declarations are scanned once for all requested input types.
Deterministic sorting adds up to O(n log n). Dependency fingerprinting also
sorts registry file names and reads the relevant file and contract bytes.
Pydantic model validation has additional costs; this is not an O(n) guarantee
for the complete call. The indexes require O(n) additional memory.
"""

from collections.abc import Mapping, Sequence
from pathlib import Path

from comeni_core.artifact.lockfile import Locator, Lockfile
from comeni_core.artifact.param_refs import extract_param_refs
from comeni_core.artifact.pipeline import (
    AiPoint,
    AiProvenance,
    CallArg,
    Channel,
    ExtArgs,
    MetaEntry,
    MetaKeyOf,
    ModuleRef,
    PartsWiring,
    Pipeline,
    PortJoin,
    RegistryProvenance,
    RunRule,
    Setting,
    SheetFact,
    Step,
    StepInput,
    TableShape,
    Why,
    _no_flags_why,
    crossed_steps,
)
from comeni_core.declared.constraints import Setup, evaluate, rows_of, sentence, setup_of
from comeni_core.declared.contract import ModuleContract
from comeni_core.declared.fact_kinds import fact_kind
from comeni_core.declared.measurement import Measurement, MeasurementRegistry
from comeni_core.declared.registry import Registry
from comeni_core.declared.vocabulary import Vocabulary
from comeni_core.diagnostics import coded
from comeni_core.goal.asked import Goal, InputState
from comeni_core.goal.profile import DataProfile, Measured
from comeni_core.plan.at_run import (
    AtRun,
    AtRunFact,
    AtRunRow,
    AtRunSource,
    SampleRule,
    condition_of,
)
from comeni_core.plan.ir import IREdge, IRNode, PipelineIR, ResolvedValue
from comeni_core.plan.tiers import Grain, InputForm, Tier, ValueSource
from comeni_core.spell.marks import LayerName, ParamValue
from comeni_core.spell.routes import Via

# ---------------- PIPELINE CONSTRUCTION ----------------


def of(
    ir: PipelineIR,
    registry: Registry,
    vocab: Vocabulary,
    measurements: MeasurementRegistry | None = None,
    layers: Sequence[Path] = (),
    *,
    goal: Goal,
    ai: AiProvenance | None = None,
    locators: Mapping[LayerName, Locator] | None = None,
    layer_digests: Sequence[str] | None = None,
) -> Pipeline:
    """Build a Pipeline from resolved nodes, edges, decisions, and declarations.

    Requires the original goal and records its resolved profile. Fingerprints
    contracts and layers, builds input channels and steps, and records registry
    and AI provenance. Model construction validates the resulting artifact.
    """

    lock = Lockfile.of(ir, registry, layers, locators, layer_digests)
    pinned = {entry.id: entry for entry in lock.contracts}

    # The first edge into a port is its source; any other is a branch rejoining it (#466).
    incoming_edges: dict[tuple[str, str], IREdge] = {}
    rejoining: dict[tuple[str, str], list[str]] = {}
    for edge in ir.edges:
        key = (edge.to_node, edge.to_port)
        if key in incoming_edges:
            rejoining.setdefault(key, []).append(f"{edge.from_node}.{edge.from_port}")
        else:
            incoming_edges[key] = edge
    assigned_channels = _named(ir)

    # Build channels before wiring step inputs to their names.
    channels = _channels(ir, registry, vocab, measurements, incoming_edges, assigned_channels,
                         units=set(goal.constraints.units))
    default_channels_by_type = {channel.type_id: channel.name for channel in channels}

    steps = []
    params_of = {channel.name: channel.param for channel in channels}
    # Where a sample is spread into parts and gathered back (#466, stage 6).
    spreading = {n.id for n in ir.nodes
                 if any(o.fans_out is not None for o in registry.get(n.contract_id).produces)}
    on_parts = {n.id for n in ir.nodes if n.parts is not None and n.parts.on}
    for node in ir.nodes:
        contract = registry.get(node.contract_id)
        entry = pinned[node.contract_id]
        wiring = _inputs(
            node, contract, incoming_edges, assigned_channels, default_channels_by_type,
            rejoining, spreading=spreading, on_parts=on_parts,
        )
        fed = {w.port: params_of[w.channel] for w in wiring if w.channel is not None}
        settings, sample_rules = _per_sample(contract, node, _settings(node, contract), goal,
                                             measurements, ir)
        steps.append(
            Step(
                id=node.id,
                module=ModuleRef(
                    contract_id=node.contract_id,
                    digest=entry.digest,
                    container=entry.container,
                ),
                process=contract.nf_process,
                include=contract.nf_include,
                why=_why(node.selection),
                presence=_why(node.presence),
                ext_args=_ext_args(contract),
                inputs=wiring,
                call=_call(contract, _off(node)),
                settings=settings,
                input_states=list(node.inputs),
                sample_rules=sample_rules,
                guard=node.guard,
                parts=node.parts,
                run_rules=_run_rules(contract, node, fed),
            )
        )
    channels = _optional_channels(channels, steps, registry)
    # A study input supplied as several items, each sample meeting each (#466, stage 6).
    channels = _tables(channels, steps, ir, registry, set(goal.constraints.tables))
    # A key a port groups by is a column of its own, whether or not anybody said so (#466).
    keys = sorted(_relations(ir, registry, set(goal.constraints.tables)))
    sheet_facts = _sheet_facts(ir, goal, measurements, channels, grouping=keys)

    return Pipeline(
        # Save the resolved profile with the original intent and inputs.
        intent=goal.intent,
        facts=goal.model_copy(update={"profile": ir.profile}).facts,
        registry=RegistryProvenance(
            layers=list(lock.layers),
            displaced=list(ir.displaced),
            unverified=list(ir.unverified),
        ),
        # Availability comes from the caller; decisions alone cannot establish it.
        ai=_read_upstream(ai or AiProvenance(available=[], used=[]), ir.profile),
        steps=steps,
        confirms=list(ir.confirms),
        sheet_facts=sheet_facts,
        channels=channels,
        input_form=InputForm.SAMPLESHEET if sheet_facts else _form(channels),
        decisions=list(ir.decisions),
    )


def _relations(ir: PipelineIR, registry: Registry, tables: set[str] = frozenset()) -> set[str]:  # type: ignore[assignment]
    """The facts a step relates samples by (#466): a key it groups by, a fact a port selects
    on, and the key or reference a pair or a control joins on. Each is a samplesheet column,
    except a fact a port reading a table selects on, which is a column of that table."""
    found: set[str] = set()
    for node in ir.nodes:
        contract = registry.get(node.contract_id)
        for port in contract.consumes:
            found |= {port.by} if port.by else set()
            if port.type_id not in tables:
                found |= set(port.select or {})
        found |= {spec.key for spec in contract.nf_inputs if spec.key}
    return found


def _sheet_facts(ir: PipelineIR, goal: Goal, measurements: MeasurementRegistry | None,
                 channels: Sequence[Channel] = (), grouping: Sequence[str] = ()
                 ) -> list[SheetFact]:
    """The samplesheet's fact columns (#466): every fact a person said differs between samples.
    Required, unless a step the build added measures it for a run-time setting, when a blank or
    `auto` cell is measured. Sorted by column."""
    if measurements is None or not (goal.constraints.varies or grouping):
        return []
    auto = {f.measurement for node in ir.nodes for binding in node.params
            if binding.value.at_run is not None for f in binding.value.at_run.facts
            if f.source is AtRunSource.CELL_OR_MEASURED}
    auto |= {f.measurement for node in ir.nodes if node.guard is not None
             for f in node.guard.lookup.facts if f.source is AtRunSource.CELL_OR_MEASURED}
    found = []
    for fact in sorted({*goal.constraints.varies, *grouping}):
        declared = measurements.get(fact)
        # A fact read off the row (#466) is its input's second file being there: no column.
        second = next((c.columns[1] for c in channels
                       if c.type_id == declared.describes and len(c.columns) > 1), None)
        from_row = declared.row if declared.row and second else None
        keys = [MetaKeyOf(key=fact)]
        if declared.meta_key and declared.meta_key != fact:
            keys.append(MetaKeyOf(key=declared.meta_key, translate=list(declared.meta_values)))
        found.append(SheetFact(
            measurement=fact, column=second if from_row else fact, kind=declared.kind,
            values=list(declared.values), minimum=declared.minimum, maximum=declared.maximum,
            # A reference may be blank: the sample names none (#466).
            required=(fact not in auto and not from_row
                      and not fact_kind(declared.kind).refers_to_row),
            auto=fact in auto and not from_row,
            from_row=from_row, describes=declared.describes,
            meta=keys,
            why=Why(tier=Tier.STRUCTURAL, source=ValueSource.SAID,
                    reason=(f"a step groups samples by {fact}, so each row names its {fact}"
                            if fact in grouping and fact not in goal.constraints.varies else
                            f"you said {fact} differs between samples, so each row states it"
                            + (", or leaves it blank to be measured" if fact in auto else ""))),
        ))
    return sorted(found, key=lambda f: f.column)



# ---------------- STEP DETAILS AND METADATA ----------------


def _ext_args(contract: ModuleContract) -> ExtArgs:
    """Normalize a contract's baseline flags and their stated reason into ExtArgs.

    Accepts either a bare string or a declaration with a template and reason.
    """
    declared = contract.ext_args
    if isinstance(declared, str):
        return ExtArgs.model_validate(declared) if declared else ExtArgs(why=_no_flags_why())
    return ExtArgs(
        template=declared.template,
        why=Why(
            tier=Tier.STRUCTURAL,
            source=ValueSource.RESOLVER,
            reason=declared.because or "declared by the contract with no stated reason",
            for_value=declared.template,
        ),
    )


def _meta_entry(
    key: str, measurement: Measurement, value: ParamValue | list[ParamValue], entry: Measured | None
) -> MetaEntry:
    """Build channel metadata with the measurement value and its provenance.

    Records whether the value was measured, read by AI, or asserted in the goal,
    including available measurement counts, citations, and descriptions.
    """
    source = entry.source if entry is not None else ValueSource.SAID
    by = entry.by if entry is not None else None

    if source is ValueSource.MEASURED:
        measurer = " + ".join(entry.pieces) if entry is not None and entry.pieces else by
        reason = f"measured by {measurer}" if measurer else "measured"
        evidence = entry.evidence if entry is not None else None
        if evidence is not None and evidence.records is not None:
            reason = f"{reason}, on {evidence.records:,} reads"
        elif evidence is not None and evidence.rows is not None:
            reason = f"{reason}, on {evidence.rows:,} rows of reads"
    elif source is ValueSource.MODEL:
        reason = "read by AI from the start of a sample; check it"
    else:
        reason = "asserted in the goal; no profiling run established it"
    if measurement.cite:
        reason = f"{reason}; {measurement.cite}"
    if measurement.description:
        reason = f"{reason} — {measurement.description}"

    return MetaEntry(
        key=key,
        value=value,
        why=Why(
            tier=Tier.STRUCTURAL,
            source=source,
            reason=reason,
            for_value=value,
        ),
    )


def _why(value: ResolvedValue) -> Why:
    """Copy a resolved value's provenance, including the value it explains."""
    return Why(
        tier=value.tier,
        source=value.source,
        reason=value.reason,
        premise=list(value.premise),
        axis_reason=value.axis_reason,
        for_value=value.value,
        from_layer=value.from_layer,
        displaced_layer=value.displaced_layer,
        overrode=value.overrode,
    )


def _settings(node: IRNode, contract: ModuleContract) -> list[Setting]:
    """Pair resolved parameter values with their contract-defined output routes.

    Sorts settings by name and rejects parameters not declared by the contract.
    """
    routes = {param.name: param for param in contract.params}
    orphaned = sorted({b.name for b in node.params} - set(routes))
    if orphaned:
        raise ValueError(
            coded("MD0216", f"{node.id} carries resolved value(s) for {', '.join(orphaned)}, which "
            f"{contract.id} does not declare as a parameter, so nothing would carry them to "
            f"the tool. `mendel explain MD0216`.")
        )
    return [
        Setting(
            name=binding.name,
            value=binding.value.value,
            via=routes[binding.name].via,
            key=routes[binding.name].key,
            template=routes[binding.name].template,
            why=_why(binding.value),
            at_run=binding.value.at_run,
        )
        for binding in sorted(node.params, key=lambda b: b.name)
    ]


def _off(node: IRNode) -> frozenset[str]:
    """The optional inputs this step leaves out (#460)."""
    return frozenset(r.port for r in node.inputs if r.state is InputState.OFF)


def _call(contract: ModuleContract, off: frozenset[str] = frozenset()) -> list[CallArg]:
    """Copy the contract's ordered process input signature into call arguments.

    Records ports, literals, empty inputs, setting references, joins, and reasons. An entry
    whose inputs are all left out passes its declared empty tuple (`absent`, #460).
    """
    return [
        CallArg(
            ports=list(spec.ports),
            literal=spec.literal,
            empty_width=(spec.absent if spec.ports and set(spec.ports) <= off
                         else spec.empty) or None,
            from_setting=spec.param or None,
            join=None if isinstance(spec.join, dict) else spec.join,
            key=spec.key,
            joins=([PortJoin(port=p, join=spec.join[p]) for p in spec.ports[1:]]
                   if isinstance(spec.join, dict) else []),
            pad=spec.pad,
            why=(
                Why(
                    tier=Tier.STRUCTURAL,
                    source=ValueSource.RESOLVER,
                    reason=spec.because,
                    for_value=spec.literal,
                )
                if spec.because
                else None
            ),
        )
        for spec in contract.input_signature()
    ]


# ---------------- INPUT CONNECTIONS AND CHANNELS ----------------


def _inputs(
    node: IRNode,
    contract: ModuleContract,
    incoming_edges: dict[tuple[str, str], IREdge],
    assigned_channels: dict[str, str],
    default_channels_by_type: dict[str, str],
    rejoining: Mapping[tuple[str, str], list[str]] | None = None,
    spreading: set[str] = frozenset(),  # type: ignore[assignment]
    on_parts: set[str] = frozenset(),  # type: ignore[assignment]
) -> list[StepInput]:
    """Connect each consumed port to an upstream output or an external channel.

    Uses explicit channel assignments where present, otherwise the type's default
    channel. Marks multi-item ports for gathering on either input route.
    """
    inputs = []
    off = _off(node)
    for port in contract.consumes:
        if port.name in off:
            continue
        edge = incoming_edges.get((node.id, port.name))
        # Multi-item ports gather both upstream outputs and external inputs.
        gather = port.many
        if edge is not None:
            inputs.append(
                StepInput(
                    port=port.name,
                    source=f"{edge.from_node}.{edge.from_port}",
                    states=sorted(edge.states),
                    gather=gather,
                    mixed=sorted((rejoining or {}).get((node.id, port.name), [])),
                    by=port.by,
                    select=_select(port),
                    parts=(PartsWiring.SPREAD if edge.from_node in spreading
                           else PartsWiring.GATHER if gather and edge.from_node in on_parts
                           else None),
                )
            )
        else:
            assigned = (
                assigned_channels.get(f"{node.id}.{port.name}")
                or default_channels_by_type[node.entry_type(port.name, port.type_id)]
            )
            inputs.append(StepInput(port=port.name, channel=assigned, gather=gather,
                                    by=port.by, select=_select(port)))
    return inputs


def _tables(channels: list[Channel], steps: list[Step], ir: PipelineIR, registry: Registry,
            tables: set[str]) -> list[Channel]:
    """Each study input a person supplies as a table gets its shape: its items' name on `meta`
    (the type's family), its file columns, and the item facts a port selects on (#466).

    Refuses a step joining a crossed output by sample with another channel (MD0348): each sample
    has one result per row there, and the join would keep only one."""
    out = []
    for channel in channels:
        if channel.type_id not in tables:
            out.append(channel)
            continue
        facts = sorted({
            fact for node in ir.nodes for port in registry.get(node.contract_id).consumes
            if port.select and any(i.channel == channel.name and i.port == port.name
                                   for s in steps if s.id == node.id for i in s.inputs)
            for fact in port.select})
        out.append(channel.model_copy(update={"table": TableShape(
            name=channel.type_id.split(".")[0], columns=channel.columns, facts=facts)}))
    tabled = {c.name for c in out if c.table is not None}
    study = {c.name for c in out if c.grain is Grain.STUDY}
    for step in steps:
        for item in step.inputs:
            if item.select and item.channel in study - tabled:
                # One item for the study, filtered away, and nothing after it would run.
                raise ValueError(coded(
                    "MD0347", f"{step.id} selects on {item.channel}, which is one item for the "
                    "study, not a table of several — `mendel explain MD0347`."))
        if len([i for i in step.inputs if i.channel in tabled]) > 1:
            raise ValueError(coded(
                "MD0348", f"{step.id} reads two tables; a step crosses its samples with one — "
                "`mendel explain MD0348`."))
    crossed = crossed_steps(steps, out)
    for step in steps:
        if step.id not in crossed or any(i.channel in tabled for i in step.inputs):
            continue
        # After the cross each sample has one item per row: a join, a group or a parts gather
        # by sample would match one of them, or none (final review 2).
        relates = any(len(arg.ports) > 1 for arg in step.call) or any(
            i.by is not None or i.parts is not None for i in step.inputs)
        if relates:
            raise ValueError(coded(
                "MD0348", f"{step.id} relates items by sample after a table was crossed with "
                "the samples, and each sample has one item per row there — "
                "`mendel explain MD0348`."))
    return out


def _select(port) -> list:
    """A port's selection, in the closed tests a run-time lookup uses (#466). Sorted by fact."""
    from comeni_core.plan.at_run import condition_of

    return [condition_of(fact, expected) for fact, expected in sorted((port.select or {}).items())]


def _optional_channels(
    channels: list[Channel], steps: list[Step], registry: Registry
) -> list[Channel]:
    """Mark a channel optional when every step it feeds has it as an optional input (#460).

    One required consumer makes it required: a run cannot leave a file empty that another
    step needs. An optional channel carries the empty tuple its consumers take instead; the
    constraints a run must settle are on those steps (`Step.run_rules`)."""
    consumers: dict[str, list[tuple[Step, str]]] = {}
    for step in steps:
        for wiring in step.inputs:
            if wiring.channel is not None:
                consumers.setdefault(wiring.channel, []).append((step, wiring.port))
    marked = []
    for channel in channels:
        fed = consumers.get(channel.name, [])
        widths = []
        for step, port in fed:
            states = {r.port: r.state for r in step.input_states}
            if states.get(port) is not InputState.OPTIONAL:
                break
            contract = registry.get(step.module.contract_id)
            # Alone in its slot the channel is the argument, so it takes the slot's empty
            # tuple; inside a shared slot it is one `[meta, file]` among others (#464).
            widths += [e.absent if len(e.ports) == 1 else 2
                       for e in contract.input_signature() if port in e.ports]
        else:
            if fed and len(set(widths)) > 1:
                # One empty tuple feeds every consumer, and Nextflow matches its arity.
                raise ValueError(
                    f"optional input {channel.name} feeds steps whose empty placeholders "
                    f"differ in width ({', '.join(str(w) for w in sorted(set(widths)))}), "
                    "so one run cannot leave it empty for all of them; make it required "
                    "for one of them")
            if fed:
                channel = channel.model_copy(update={"optional": True,
                                                     "absent_width": widths[0]})
        marked.append(channel)
    return marked


def _run_rules(contract: ModuleContract, node: IRNode, fed: dict[str, str]) -> list[RunRule]:
    """The step's constraints only a run can settle, as the pipeline params they concern, so the
    pipeline and the run sheet can check them (#460). A row about an input fed by another step
    or about a param was settled at build time, and is not here."""
    said = set(_run_sentences(contract, node))
    rules = []
    for row in rows_of(contract):
        says = sentence(row)
        if says not in said:
            continue
        given = [fed[k.partition(".")[2]] for k in row.when
                 if k.startswith("given.") and k.partition(".")[2] in fed]
        ports = [k.partition(".")[2] for k in row.when if k.startswith("given.")]
        named = sorted({n for n in [*ports, *row.requires, *row.forbids]
                        if n in fed and fed[n] != n})
        # The person launching sets params, not ports: QUAST's guard said `fasta` where they set
        # `--fasta_2` (#467). The sentence stays the rule's; the params follow it.
        shown = says + ("; set " + ", ".join(f"`{n}` as --{fed[n]}" for n in named)
                        if named else "")
        rule = RunRule(given=sorted(given),
                       requires=sorted(fed[n] for n in row.requires if n in fed),
                       forbids=sorted(fed[n] for n in row.forbids if n in fed), says=shown)
        # A row with no condition left to test still binds the run when it forbids something:
        # `forbids: [gff]` becomes `if (params.gff) error` (second review I3). One that only
        # requires, with nothing given, would already be a build-time refusal.
        keeps = rule.forbids or (rule.given and rule.requires)
        if keeps and rule not in rules:
            rules.append(rule)
    return rules


def _fact_cases(name: str, contract: ModuleContract, measurements: MeasurementRegistry) -> list:
    """The values a sample's fact may take, for a contract's rows to be tried against: an
    enum's values or a boolean's two, else the numbers the rows name and either side of them;
    and `None`, a sample whose value is missing."""
    declared = measurements.get(name)
    if (choices := fact_kind(declared.kind).choices(declared.values)) is not None:
        return [*choices, None]
    named: set = set()
    for row in rows_of(contract):
        expected = row.when.get(f"fact.{name}")
        if isinstance(expected, dict):
            # `{in: [...]}` and `{not: x}` name their values (Task 7 review).
            literals = expected.get("in", [expected.get("not")])
        elif isinstance(expected, str) and " " in expected:
            literals = [expected.partition(" ")[2]]
        else:
            literals = [expected]
        for literal in literals:
            try:
                named.add(float(literal))
            except (TypeError, ValueError):
                continue
    # One value at least, so `present` has a sample to hold for.
    return [*sorted({v + d for v in named or {0.0} for d in (-1, 0, 1)}), None]


def _per_sample(contract: ModuleContract, node: IRNode, settings: list[Setting], goal: Goal,
                measurements: MeasurementRegistry | None, ir: PipelineIR
                ) -> tuple[list[Setting], list[SampleRule]]:
    """The step's rules that read a per-sample fact and that some samples break (#466). A
    setting the rule forbids for those samples is left unset for them where a default or a rule
    gave it; a person's value, or a requirement nothing can supply, stops such a sample in the
    run, naming it. A fact the run does not carry (neither a samplesheet column nor a measured
    one) cannot be settled per sample, and its rows are left out."""
    names = sorted({k.partition(".")[2] for row in rows_of(contract) for k in row.when
                    if k.startswith("fact.")})
    if not names or measurements is None:
        return settings, []
    sources = {f: AtRunSource.CELL for f in goal.constraints.varies}
    sources |= {m.measurement: AtRunSource.MEASURED for m in ir.meta_at_run
                if m.measurement not in sources}
    known = {m.measurement: m.value for m in ir.profile.measurements
             if m.measurement in names and not isinstance(m.value, list)}
    unknown = {f: _fact_cases(f, contract, measurements) for f in names if f not in known}
    states = {r.port: r.state for r in node.inputs}
    given = {p.name for p in contract.consumes if p.required}
    given |= {p for p, st in states.items() if st is InputState.REQUIRED}
    params = {st.name: st.value for st in settings}
    verdict = evaluate(contract, Setup(
        given=frozenset(given), params=params, facts=known, unknown_facts=unknown,
        unknown=frozenset(p for p, st in states.items() if st is InputState.OPTIONAL)))
    by_name = {st.name: st for st in settings}
    rules: list[SampleRule] = []
    optional = {p for p, st in states.items() if st is InputState.OPTIONAL}
    ports = {p.name for p in contract.consumes}
    for row in rows_of(contract):
        says = sentence(row)
        read = [k.partition(".")[2] for k in row.when if k.startswith("fact.")]
        if not read:
            continue
        if all(f in known for f in read) and says in verdict.sentences:
            # Every sample's value is known and breaks the rule (Task 7 review, Critical).
            _broken_by_every_sample(row, says, by_name, contract)
            continue
        if says not in verdict.per_sample:
            continue
        # The guard tests the sample's facts only: a row that also depends on an input each
        # run may leave empty, or that names a port rather than a setting, cannot be settled
        # per sample this way and is left out (Task 7 review; deferred).
        if any(k.startswith("given.") and k.partition(".")[2] in optional for k in row.when):
            continue
        if any(n in ports for n in (*row.requires, *row.forbids)):
            continue
        if any(f not in sources for f in read):
            continue
        when = sorted((condition_of(k.partition(".")[2], v) for k, v in row.when.items()
                       if k.startswith("fact.")), key=lambda c: c.fact)
        stops = list(row.requires)
        for name in row.forbids:
            setting = by_name.get(name)
            # A person's value, or a model's answer flagged for review, is an explicit choice:
            # a sample it does not suit stops, visibly, rather than ignoring it unseen.
            mine = setting is not None and setting.why.source in (
                ValueSource.HUMAN, ValueSource.SAID, ValueSource.MODEL)
            if setting is None or mine or setting.at_run is not None or setting.via is not Via.EXT:
                stops.append(name)
                continue
            by_name[name] = setting.model_copy(update={"at_run": AtRun(
                facts=[AtRunFact(measurement=f, meta_key=f, source=sources[f]) for f in read],
                rule=f"constraint:{contract.id}", rows=[AtRunRow(when=when, then=None)],
                fallback=setting.value, fallback_reason=f"not set where {says}")})
        if stops:
            rules.append(SampleRule(when=when, says=f"{says} ({', '.join(sorted(stops))})"))
    return [by_name[st.name] for st in settings], rules


def _broken_by_every_sample(row, says: str, by_name: dict, contract: ModuleContract) -> None:
    """A rule every sample breaks, their facts known before the build: a setting a default or a
    rule gave is not passed at all; a person's or a model's value, or a requirement, is refused
    (MD0337), never shipped."""
    for name in row.forbids:
        setting = by_name.get(name)
        if setting is None or setting.value is None:
            continue
        if setting.why.source in (ValueSource.HUMAN, ValueSource.SAID, ValueSource.MODEL):
            raise ValueError(coded(
                "MD0337", f"{contract.id}: {says}, and every sample's value is known to break "
                f"it, so {name} cannot be set — `mendel explain MD0337`."))
        by_name[name] = setting.model_copy(update={
            "value": None,
            "why": setting.why.model_copy(update={"reason": f"not set: {says}"}),
        })
    if row.requires:
        raise ValueError(coded(
            "MD0337", f"{contract.id}: {says}, and every sample's value is known to break it "
            "— `mendel explain MD0337`."))


def _run_sentences(contract: ModuleContract, node: IRNode) -> list[str]:
    return evaluate(contract, setup_of(contract, node)).holds_at_run_time


def _form(channels: Sequence[Channel]) -> InputForm:
    """A samplesheet for every pipeline with a sample-scoped channel (#650): a CSV cell holds any
    file Nextflow reads, a signed link to a cloud object included, which a folder pattern
    cannot. `DIRECT` is left for a pipeline with no per-sample input, and for saved files."""
    return (
        InputForm.SAMPLESHEET
        if any(c.grain is Grain.SAMPLE for c in channels) or any(c.units for c in channels)
        else InputForm.DIRECT
    )


def _wanted(
    ir: PipelineIR,
    registry: Registry,
    incoming_edges: dict[tuple[str, str], IREdge],
    assigned_channels: dict[str, str],
) -> list[tuple[str, str]]:
    """List explicit channels, then default channels needed by unconnected ports.

    An empty name requests a derived name. Explicit assignments cover their ports;
    remaining ports get one default channel per type, sorted by type ID.
    """
    defaulted: set[str] = set()
    for node in ir.nodes:
        off = _off(node)
        for port in registry.get(node.contract_id).consumes:
            if (node.id, port.name) in incoming_edges or port.name in off:
                continue
            if f"{node.id}.{port.name}" not in assigned_channels:
                defaulted.add(node.entry_type(port.name, port.type_id))
    return [(c.name, c.type_id) for c in ir.channels] + [
        ("", type_id) for type_id in sorted(defaulted)
    ]


def _named(ir: PipelineIR) -> dict[str, str]:
    """Map each explicitly assigned node.port to its channel name."""
    return {port: channel.name for channel in ir.channels for port in channel.ports}


def _channels(
    ir: PipelineIR,
    registry: Registry,
    vocab: Vocabulary,
    measurements: MeasurementRegistry | None,
    incoming_edges: dict[tuple[str, str], IREdge],
    assigned_channels: dict[str, str],
    units: set[str] = frozenset(),  # type: ignore[assignment]
) -> list[Channel]:
    """Build external input channels from the IR, vocabulary, and measurements.

    Keeps explicit names and scope choices, supplies defaults for other channels,
    and records expressions, parameter references, columns, metadata, and test data.
    Channel names and parameter names use separate collision tracking.
    """
    names: dict[str, None] = {}
    params: dict[str, None] = {}
    name_suffixes: dict[str, int] = {}
    param_suffixes: dict[str, int] = {}
    declared_channels = {channel.name: channel for channel in reversed(ir.channels)}
    profile_entries = {entry.measurement: entry for entry in reversed(ir.profile.measurements)}
    wanted = _wanted(ir, registry, incoming_edges, assigned_channels)
    sources_by_type = (
        measurements.meta_sources_by_type({type_id for _, type_id in wanted}, ir.profile)
        if measurements and wanted else {}
    )
    channels = []
    for given, type_id in wanted:
        sourced = sources_by_type.get(type_id, {})
        template = vocab.entry_channels.get(type_id) or _default_entry()
        # Preserve explicit names; derive names only for default channels.
        name = given or _unique(_stem(type_id), names, name_suffixes)
        if given:
            names[given] = None
        param = _unique(vocab.params.get(type_id) or _stem(type_id), params, param_suffixes)
        expression = _substitute(template, param)
        declared = vocab.test_data.get(type_id)
        declared_channel = declared_channels.get(name)
        chosen = declared_channel.grain if declared_channel is not None else None
        wide = vocab.columns.get(type_id, 1)
        channels.append(
            Channel(
                columns=[name] if wide == 1 else [f"{name}_{n}" for n in range(1, wide + 1)],
                grain=Grain(chosen.value) if chosen else Grain(
                    vocab.grains.get(type_id, Grain.SAMPLE)
                ),
                units=type_id in units,
                why=_why(chosen) if chosen else None,
                name=name,
                param=param,
                type_id=type_id,
                params=extract_param_refs(expression),
                expression=expression,
                meta=[
                    _meta_entry(key, *sourced[key], profile_entries.get(sourced[key][0].id))
                    for key in sorted(sourced)
                ],
                test_data=[declared] if isinstance(declared, str) else list(declared or []),
                # Facts the run measures on this input, for a run-time setting (#217).
                meta_at_run=sorted((m for m in ir.meta_at_run if m.type_id == type_id),
                                   key=lambda m: m.measurement),
            )
        )
    return channels


# ---------------- CHANNEL NAMES AND EXPRESSIONS ----------------


def _stem(type_id: str) -> str:
    """Derive a name from the type ID's last segment, replacing hyphens with underscores."""
    return type_id.rsplit(".", 1)[-1].replace("-", "_")


def _unique(
    stem: str, taken: dict[str, None], next_suffix: dict[str, int] | None = None
) -> str:
    """Reserve a free name: stem, stem_2, stem_3, and so on.

    A shared suffix index avoids retrying occupied suffixes on repeated calls.
    """
    if stem not in taken:
        taken[stem] = None
        return stem
    n = next_suffix.get(stem, 2) if next_suffix is not None else 2
    while True:
        candidate = f"{stem}_{n}"
        if candidate not in taken:
            taken[candidate] = None
            if next_suffix is not None:
                next_suffix[stem] = n + 1
            return candidate
        n += 1


PLACEHOLDER = "{param}"
"""Literal parameter-name placeholder in vocabulary entry-channel expressions."""


def _substitute(expression: str, param: str) -> str:
    """Replace each literal {param} placeholder with the channel's parameter name."""
    return expression.replace(PLACEHOLDER, param)


def _default_entry() -> str:
    """Supply a file input expression when the vocabulary defines none.

    Each matched path becomes `[ [id: <its base name>], file ]`, as the curated types declare. It
    was `[ [:], f ]`, so a module read `meta.id` as null and QUAST named every output `null`:
    several samples would overwrite each other (#467).
    """
    return (
        "Channel.fromPath(params.{param}, checkIfExists: true).map { f -> [ [id: f.baseName], f ] }"
    )


# ---------------- AI PROVENANCE ----------------


def _read_upstream(ai: AiProvenance, profile: DataProfile | None) -> AiProvenance:
    """Record characterisation as available and used for AI-sourced measurements.

    Preserves the caller's other AI provenance and avoids duplicate entries.
    """
    if profile is None or not any(m.source is ValueSource.MODEL for m in profile.measurements):
        return ai
    point = AiPoint.CHARACTERISE

    def with_point(points: list[AiPoint] | None) -> list[AiPoint]:
        return [*(points or []), *([] if point in (points or []) else [point])]

    return ai.model_copy(
        update={"available": with_point(ai.available), "used": with_point(ai.used)}
    )
