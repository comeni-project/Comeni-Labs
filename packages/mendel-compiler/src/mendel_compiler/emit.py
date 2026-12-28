"""Render a resolved ``Pipeline`` as deterministic Nextflow DSL2 and configuration."""

import re
from dataclasses import dataclass
from pathlib import Path

from comeni_core.artifact import outputs
from comeni_core.artifact.pipeline import (
    Grain,
    PartsWiring,
    Pipeline,
    Step,
    crossed_steps,
)
from comeni_core.artifact.wiring import sources
from comeni_core.diagnostics import coded
from comeni_core.goal.asked import InputState
from comeni_core.plan.at_run import AtRun, AtRunFallback, AtRunSource
from comeni_core.runtime import Runtime
from comeni_core.spell.directives import NEXTFLOW_VERSION, UNITS, Unit
from comeni_core.spell.marks import substitutable
from comeni_core.spell.routes import Join, Via, route
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from mendel_compiler.groovy import (
    _as_value,
    _channel_name,
    _empty,
    _groovy_text,
    _render_literal,
)
from mendel_compiler.groovy_lookup import closure, condition
from mendel_compiler.inputs import form_of
from mendel_compiler.sheet import (  # noqa: F401  re-exported for callers of emit
    SAMPLE_COLUMN,
    SAMPLESHEET,
    STUB_SAMPLESHEET,
    TEST_SAMPLESHEET,
    _from_samplesheet,
    _merging,
    stub_samplesheet,
    test_samplesheet,
)

_TEMPLATES = Path(__file__).parent / "templates"


# `_render_comment` lived here and is deleted. A27 needed it because `reason` was
# interpolated into `// {{ value.reason }}`, where a newline made the rest of the line
# Groovy. Nothing interpolates prose into `main.nf` any more — reasons live in
# `pipeline.yml`, beside the value they explain — so the renderer had no caller.
#
# Deleted rather than kept "in case": dead defensive code reads as protection and provides
# none, and a reader finding it would reasonably conclude prose still reaches this file.
# The property it defended is asserted at its new address, in the two A27 tests that watch
# `pipeline.yml`.


def _render_process_name(name: str) -> str:
    """A Groovy identifier, at the point it is written into a declaration.

    `nf_process` is an `NfIdentifier` and validated at contract load. This is the second
    half of the same argument as `_render_comment`: `nextflow.config` is assembled by
    Python f-strings, `withName: {nf_process}` was raw, and an emitter that trusts its
    input is one refactor away from being the only check.
    """
    if not (name.isascii() and name.isidentifier()):
        raise ValueError(
            f"{name!r} is not a Nextflow identifier and is about to be written into a "
            f"declaration. A contract cannot carry one; something bypassed the type."
        )
    return name


def _process_of(pipeline: Pipeline, node_id: str) -> str:
    return next(step.process for step in pipeline.steps if step.id == node_id)


def _port_expression(pipeline: Pipeline, step: Step, port_name: str,
                     measured: dict[str, str] | None = None) -> str:
    """Where this port's data comes from: an upstream process, or an entry channel.

    **`.collect()` when the port gathers**, which is fan-in: one invocation over the whole
    channel rather than one per item. MULTIQC is the case — it consumes `qc.report` from every
    sample, and without this the workflow says `MULTIQC(ch_qc_report)` and produces N reports
    where the point of the tool is to produce one.

    Distinct from phase 4.2's `.first()`, which is the *other* direction: `first()` takes one
    item and makes a value channel that can be consumed any number of times, and `collect()`
    gathers a whole channel into one list item. One stops a reference capping the run; the other
    stops an aggregator running per sample.
    """
    wiring = next(item for item in step.inputs if item.port == port_name)
    if wiring.source is not None:
        node_id, _, from_port = wiring.source.partition(".")
        expression = f"{_process_of(pipeline, node_id)}.out.{from_port}"
        # Branches of a tool chosen per sample rejoin here: each sample arrives from one (#466).
        for other in wiring.mixed:
            node_id, _, from_port = other.partition(".")
            expression += f".mix({_process_of(pipeline, node_id)}.out.{from_port})"
    else:
        # An input whose `meta` carries a fact the run measures reads the joined channel; the
        # steps that measure it read the raw one (#217).
        expression = (measured or {}).get(wiring.channel) or _channel_name(wiring.channel)
    if wiring.parts is PartsWiring.SPREAD:
        # Each sample's parts become items of their own (#466, stage 6). A splitter making one
        # part emits a path rather than a list.
        expression += (".flatMap { meta, parts -> def list = parts instanceof List ? parts : "
                       "[parts]; if (!list) error(\"sample ${meta.id}: its splitter made no "
                       "parts\"); list.withIndex().collect { f, i -> [ meta + [part: i, "
                       "comeni_parts: list.size()], f ] } }")
    if wiring.parts is PartsWiring.GATHER:
        # One sample's parts, gathered as soon as they are all done, never waiting for the
        # study: `groupKey` knows how many there are.
        # Keyed on the whole `meta` but the part, and merged in part order, not in the order the
        # parts finished, so the merge is the same every run (final review 5).
        whole = "findAll { it.key !in ['part', 'comeni_parts'] }"
        return (f"{expression}.map {{ meta, f -> [ groupKey(meta.{whole}, meta.comeni_parts), "
                "[meta, f] ] }.groupTuple().map { k, items -> def s = items.sort { it[0].part }; "
                f"[ s[0][0].{whole}, s.collect {{ it[1] }}.flatten() ] }}")
    if wiring.select:
        # Only the samples the port selects, such as a tumour (#466).
        held = " && ".join(condition(c, f"{step.id}.{port_name}") for c in wiring.select)
        expression = f"{expression}.filter {{ it -> def meta = it[0]; {held} }}"
    if wiring.gather and wiring.by is not None:
        # One call per group of the key, gathered once its own samples are done (#466).
        key = wiring.by
        return (f"{expression}.map {{ it -> [ groupKey(it[0].{key}, "
                f"it[0].comeni_groups['{key}']), it ] }}.groupTuple().map {{ k, items -> "
                f"[ [id: k.toString(), {key}: k.toString()], "
                "items.collect { it[1] }.flatten() ] }")
    if wiring.gather:
        # One call over the study, as `[meta, files]` like a gather per key: a bare `.collect()`
        # flattened every sample's meta in among the files, which no module declares (#507).
        return (f"{expression}.map {{ it -> it[1] }}.collect()"
                f".map {{ files -> [ [id: '{step.id}'], files ] }}")
    return expression


def _argument(pipeline: Pipeline, step: Step, arg, measured: dict[str, str] | None = None) -> str:
    if arg.empty_width:
        return _empty(arg.empty_width)
    if arg.from_setting is not None:
        # `via: positional` — a resolved value in a call position, the fourth destination.
        # A bare `val` in a module's input block has no name at the call site, so nothing in
        # `ext`, `meta` or `directive` could reach it and three real analysis decisions lived
        # as contract constants outside the tier ladder. A91.
        setting = next(
            (s for s in step.settings if s.name == arg.from_setting), None
        )
        if setting is None:
            raise ValueError(
                coded("MD0224", f"{step.id} declares a positional slot filled by "
                f"{arg.from_setting!r}, and no such setting exists. This pipeline cannot be "
                f"emitted — `mendel explain MD0224`.")
            )
        if setting.value is None:
            raise ValueError(
                coded("MD0224", f"{step.id}.{arg.from_setting} fills a positional argument and is "
                f"unanswered, so the call would read `null`. Nextflow fails at launch with a "
                f"message naming neither this setting nor this step. Answer it in "
                f"`pipeline.yml` — `mendel explain MD0224`.")
            )
        return _render_literal(setting.value)
    if not arg.ports:
        return _render_literal(arg.literal)
    expression = _ports_argument(pipeline, step, arg, measured)
    if arg.pad:
        # Empty paths for the optional files a tuple ends in, in the module's order (#507).
        return f"{expression}.map {{ it -> it + [{', '.join(['[]'] * arg.pad)}] }}"
    return expression


def _ports_argument(pipeline: Pipeline, step: Step, arg,
                    measured: dict[str, str] | None = None) -> str:
    """The channel an argument's ports make: one port's, or several joined into one tuple."""
    # A port that is off has no channel: the tuple is built from the ports that are on, and
    # `[]` then takes each left-out port's position, so the order still matches the module's
    # input block (#464). The first port that is on stands in for the head.
    off = {r.port for r in step.input_states if r.state is InputState.OFF}
    on = [name for name in arg.ports if name not in off]
    expressions = [_port_expression(pipeline, step, name, measured) for name in on]
    if len(arg.ports) == 1:
        return expressions[0]
    # Several semantic ports share one channel — featurecounts wants
    # tuple(meta, bams, annotation). The contract says how they meet, because the emitter
    # cannot know: `.combine()` pairs every sample against one shared reference and drops the
    # second tuple's meta, `.join()` matches two per-sample channels on the meta map.
    #
    # This combined unconditionally until A92. That is right for the one multi-port entry the
    # shipped registry has, and a Cartesian product for any second per-sample port — two
    # samples in gave four processes, half of them pairing one sample's data with another's,
    # and Nextflow exited 0. `--gate test` cannot see the class: the nf-core dataset has one
    # sample, so 1 x 1 == 1.
    # A per-sample input a run may leave empty is refused where the samplesheet is built
    # (#466); with one sample-scoped channel there is no samplesheet, and nothing else is
    # per-sample to pair it with, so `.join` cannot mis-pair it.
    head, *rest = expressions
    if arg.join in (Join.BY_KEY, Join.BY_REF) and len(on) == 2 == len(arg.ports):
        return _related(arg, head, rest[0])
    if arg.join in (Join.BY_KEY, Join.BY_REF) or any(
            j.join in (Join.BY_KEY, Join.BY_REF) for j in arg.joins):
        # Anything else would pair every member with every other (final review C2).
        raise ValueError(coded("MD0344", f"{step.id} relates {', '.join(arg.ports)} by a key "
                               "or a reference; only two ports may — `mendel explain MD0344`."))
    joined = "".join(
        f".join({expr})" if arg.join_for(name) is Join.BY_SAMPLE
        else f".combine({expr}.map {{ it[1] }})"
        for name, expr in zip(on[1:], rest, strict=True))
    if len(on) == len(arg.ports):
        return f"{head}{joined}"
    names = [chr(ord("a") + n) for n in range(len(on))]
    given = iter(names)
    slots = ", ".join("[]" if port in off else next(given) for port in arg.ports)
    return f"{head}{joined}.map {{ meta, {', '.join(names)} -> [ meta, {slots} ] }}"


def _related(arg, head: str, other: str) -> str:
    """Two ports of one call that relate samples (#466). `by_key`: one member of each per key,
    joined, so a patient with two normals or none stops the run naming the patient. `by_ref`:
    each sample of the first port with the item of the sample its reference names, which may
    feed several."""
    key = arg.key
    if arg.join is Join.BY_KEY:
        return (f"{head}.map {{ it -> [ it[0].{key}, it ] }}.join({other}.map {{ it -> "
                f"[ it[0].{key}, it ] }}, failOnDuplicate: true, failOnMismatch: true)"
                ".map { k, a, b -> [ a[0] ] + a[1..-1] + b[1..-1] }")
    return (f"{head}.map {{ it -> [ it[0].{key}, it ] }}.combine({other}.map {{ it -> "
            "[ it[0].id, it ] }, by: 0).map { k, a, b -> [ a[0] ] + a[1..-1] + b[1..-1] }")


def _entry_channels(pipeline: Pipeline) -> list[tuple[str, str]]:
    """Every entry channel, as `(groovy name, expression)`.

    **A `RUN`-scoped channel is emitted as a VALUE channel, and that is a correctness fix.**

    A Nextflow process with several *queue* inputs runs as many times as the **shortest** one.
    Every entry channel used to be a queue, so a reference genome — one item — capped the whole
    run: with twenty-four samples `STAR_ALIGN` ran **once** and twenty-three were silently
    dropped. No error, no warning, a green gate, and a counts matrix for one sample.

    Nobody saw it because the stub profile globs **one** sample pair, so N = 1 and the shortest
    channel is every channel. `test_fan_out.py` runs two pairs, which is the smallest fixture
    that can tell the two apart — a determinism test over the spine passes either way, which is
    the guard-that-proves-nothing shape this repository has paid for twice already.

    `.first()` rather than `.collect()`: `first()` takes the one item and makes it a value
    channel, consumable any number of times. `collect()` gathers a whole channel into a single
    *list* item, which is fan-in — a different question, and `InputPort.cardinality`'s.
    """
    return form_of(pipeline).channels(pipeline)


def _sample_guard(step: Step) -> str:
    """Each sample checked against the step's per-sample rules before the step runs (#466): one
    that breaks a rule stops the run, naming the sample and the rule."""
    checks = "; ".join(
        f"if ({' && '.join(condition(c, step.id) for c in rule.when) or 'true'}) "
        f"error(\"sample ${{meta.id}}: \" + '{_groovy_single(rule.says)}')"
        for rule in step.sample_rules)
    return f".map {{ it -> def meta = it[0]; {checks}; it }}"


def _groovy_single(text: str) -> str:
    """Text inside a Groovy single-quoted string: no interpolation, no early end."""
    return text.replace("\\", "\\\\").replace("'", "\\'")


def _run_guards(pipeline: Pipeline) -> list[str]:
    """The constraints only a run can settle (#460), checked before any process starts, so a
    run that breaks one fails at once with the reason, however it was launched."""
    guards = set()
    for step in pipeline.steps:
        for rule in step.run_rules:
            when = [f"params.{p}" for p in rule.given]
            when += [f"!params.{p}" for p in rule.requires]
            when += [f"params.{p}" for p in rule.forbids]
            guards.add(f"if ({' && '.join(when)}) {{ error \"{_groovy_text(rule.says)}\" }}")
    return sorted(guards)


def _meta_injection(step: Step) -> str:
    """A `via: meta` setting rides into the module on the meta map of its first input.

    nf-core's convention is that the first input tuple is `[meta, …]`, so the resolved value is
    merged there. Arity-agnostic — `[ it[0] + [k: v] ] + it[1..-1]` reconstructs a tuple of any
    width — because a step's first input is a 2-tuple for most modules and wider for some, and a
    fixed `{ meta, files -> … }` pattern dies on the mismatch (the same arity trap `NfInput.empty`
    exists for). Sorted for byte-identical emission; `_render_literal` single-quotes the value.
    """
    entries = sorted(
        (s.name, s.value) for s in step.settings
        if route(s.via).carried_in_meta and s.value is not None
    )
    if not entries:
        return ""
    rendered = ", ".join(f"{name}: {_render_literal(value)}" for name, value in entries)
    return f".map {{ it -> [ it[0] + [{rendered}] ] + it[1..-1] }}"


@dataclass(frozen=True)
class Call:
    """A module call as it is built: its process and arguments, written once at the end, so a
    wrapper changes an argument rather than re-parsing the text (audit 4, X16)."""

    process: str
    args: tuple[str, ...]

    @property
    def first(self) -> str:
        """The first argument: by nf-core's convention, the `[meta, …]` input."""
        return self.args[0] if self.args else ""

    def with_arg(self, n: int, arg: str) -> "Call":
        """The call with its `n`th argument replaced (a call with none takes it as its first)."""
        args = list(self.args) or [""]
        args[n] = arg
        return Call(self.process, tuple(args))

    def wrap_first(self, suffix: str) -> "Call":
        """The call with `suffix` applied to its first argument: `P((first)suffix, …)`."""
        return self.with_arg(0, f"({self.first}){suffix}")

    def render(self) -> str:
        return f"{self.process}({', '.join(self.args)})"


def _call(pipeline: Pipeline, step: Step, measured: dict[str, str] | None = None,
          guard: bool = True) -> Call:
    args = [_argument(pipeline, step, arg, measured) for arg in step.call]
    injection = _meta_injection(step)
    if injection and args:
        args[0] = f"({args[0]}){injection}"
    if guard and step.sample_rules and args:
        args[0] = f"({args[0]}){_sample_guard(step)}"
    _table_argument(pipeline, step)  # refuses a table read where it cannot be crossed
    return Call(step.process, tuple(args))


def _table_argument(pipeline: Pipeline, step: Step):
    """The call position reading a table, and the table, or None (#466)."""
    tables = {c.name: c.table for c in pipeline.channels if c.table is not None}
    for n, arg in enumerate(step.call):
        read = [i for i in step.inputs if i.port in arg.ports and i.channel in tables]
        if read:
            if n == 0 or len(arg.ports) != 1:
                raise ValueError(coded(
                    "MD0348", f"{step.id} reads the table {read[0].channel} with another input "
                    "in one tuple, or first; it reads it on its own, after the sample — "
                    "`mendel explain MD0348`."))
            return n, tables[read[0].channel]
    return None


def _crossing(pipeline: Pipeline, lines: list[str | Call]) -> list[str]:
    """Each step reading a sample and a table, its finished call turned into the pairs (#466):
    every wrapper on its sample input (a branch's filter, a tool rule, measured facts) is
    already in place, so it applies before the pairs are made rather than to one side after.
    The pairs are made once and split into the call's two inputs in step, each sample's `meta`
    carrying the row's under the table's name. A table no row of which the step reads stops the
    run rather than dropping every sample."""
    tables = {s.process: (s, _table_argument(pipeline, s)) for s in pipeline.steps}
    out = []
    for line in lines:
        if isinstance(line, str):
            out.append(line)
            continue
        step, table = tables.get(line.process, (None, None))
        if table is None:
            out.append(line.render())
            continue
        at, shape = table
        args = line.args
        name = f"ch_cross_{step.id}"
        rows = (f"{args[at]}.ifEmpty {{ error(\"each sample meets no row of {shape.name}: "
                f"{step.process} reads none of its rows\") }}")
        out.append(f"{name} = {args[0]}.map {{ [it] }}.combine({rows}.map {{ [it] }}).multiMap "
                   f"{{ s, t -> sample: [ s[0] + [{shape.name}: t[0]] ] + s.drop(1); "
                   "table: t }")
        called = tuple(f"{name}.sample" if n == 0 else f"{name}.table" if n == at else arg
                       for n, arg in enumerate(args))
        out.append(Call(line.process, called).render())
    return out


def _measuring_branch(pipeline: Pipeline) -> set[str]:
    """The steps that measure a run-time fact, and every step they descend from: they run on
    the raw inputs, before the measured fact can be joined into anyone's `meta` (#217)."""
    wanted = {m.measured_at for c in pipeline.channels for m in c.meta_at_run}
    by_id = {step.id: step for step in pipeline.steps}
    branch: set[str] = set()
    while wanted:
        node = wanted.pop()
        if node in branch:
            continue
        branch.add(node)
        wanted |= {maker for i in by_id[node].inputs for maker, _ in sources(i)}
    return branch


def _joined(pipeline: Pipeline) -> tuple[dict[str, str], list[str], dict[str, str], list[str]]:
    """Each input channel carrying run-measured facts, joined with them by `meta`: its name for
    the consumers outside the measuring branch and the lines that define it; and, for a channel
    whose measured facts the samplesheet may state (#466), the channel the measuring branch reads
    instead, of the rows that left a cell blank, with the lines defining it. A stated cell wins
    over a measurement, and `meta.comeni_from` says which each sample's value is."""
    auto = {f.measurement for f in pipeline.sheet_facts if f.auto}
    names, lines, unstated, before = {}, [], {}, []
    for channel in pipeline.channels:
        if not channel.meta_at_run:
            continue
        raw = _channel_name(channel.name)
        name = f"{raw}_measured"
        facts = [m.measurement for m in channel.meta_at_run]
        bypass = all(f in auto for f in facts)
        source = raw
        if bypass:
            blank = " || ".join(f"meta.{f} == null" for f in facts)
            source = f"{raw}_unstated"
            before.append(f"{source} = {raw}.filter {{ meta, data -> {blank} }}")
            # Only the measuring steps see just the blank rows; every other step, in the
            # branch or not, keeps every row (Task 6 review, Critical).
            unstated[channel.name] = " || ".join(f"it[0].{f} == null" for f in facts)
        # `failOnMismatch`: a sample whose measurement never matches its input must stop the
        # run, not vanish from it with exit 0 (Task 7 review).
        joins = "".join(
            f".join({_process_of(pipeline, m.measured_at)}.out.{m.measured_port}.map {{ meta, "
            f"report -> [ meta, new groovy.json.JsonSlurper().parseText(report.text)"
            f".facts?.get('{m.measurement}')?.value ] }}, failOnMismatch: true, "
            "failOnDuplicate: true)"
            for m in channel.meta_at_run
        )
        values = [f"v{n}" for n in range(len(channel.meta_at_run))]
        merged = ", ".join(
            f"{m.meta_key}: (meta.{m.meta_key} != null ? meta.{m.meta_key} : {v})"
            for m, v in zip(channel.meta_at_run, values, strict=True))
        sources = ", ".join(
            f"{m.measurement}: (meta.{m.meta_key} != null ? 'cell' : 'measured')"
            for m in channel.meta_at_run)
        expression = (f"{source}{joins}.map {{ meta, data, {', '.join(values)} -> "
                      f"[ meta + [{merged}, comeni_from: (meta.comeni_from ?: [:]) + "
                      f"[{sources}]], data ] }}")
        if bypass:
            stated = " && ".join(f"meta.{f} != null" for f in facts)
            expression = f"{raw}.filter {{ meta, data -> {stated} }}.mix({expression})"
        names[channel.name] = name
        lines.append(f"{name} = {_as_value(expression, channel.grain)}")
    return names, lines, unstated, before


def _slot(meta: str) -> int:
    """The call slot whose `meta` a name reads, by nf-core's naming: `meta` the first,
    `meta2` the second (#601)."""
    return int(meta.removeprefix("meta") or 1) - 1


def _meta_root(pipeline: Pipeline, step: Step, slot: int = 0) -> str | None:
    """The input channel whose `meta` reaches this step's input in `slot` (the first unless
    said): its own, or, through upstream steps' first inputs, the one they read. nf-core passes
    `meta` along that way."""
    by_id = {s.id: s for s in pipeline.steps}
    seen: set[str] = set()
    while step.id not in seen and len(step.call) > slot and step.call[slot].ports:
        seen.add(step.id)
        wiring = next(i for i in step.inputs if i.port == step.call[slot].ports[0])
        slot = 0
        if wiring.source is None:
            return wiring.channel
        step = by_id[wiring.source.partition(".")[0]]
    return None


_FOLDS = {
    "agree": "known.size() == vs.size() && known.toSet().size() == 1 ? known[0] : null",
    "all": "vs.every { it == true }",
    "any": "vs.any { it == true }",
    "count": "known.size()",
    "distinct": "known.toSet().size()",
    "max": "known ? known.max() : null",
    "min": "known ? known.min() : null",
    "mean": "known ? ((known.sum() as double) / known.size()) : null",
}
"""Each fold in Groovy over `vs`, every sample's value, and `known`, those with one: what
`premises._REDUCERS` does at build time (#466)."""


def _folds_of(pipeline: Pipeline) -> dict[str, list]:
    """The facts folded over the study, by the input channel whose items carry them: the one
    behind each step that reads one (#466). Sorted by fact."""
    found: dict[str, dict[str, object]] = {}
    for step in pipeline.steps:
        for setting in step.settings:
            if setting.at_run is None:
                continue
            for fact in setting.at_run.facts:
                root = _meta_root(pipeline, step)
                if fact.source is AtRunSource.FOLDED and root is not None:
                    found.setdefault(root, {})[fact.measurement] = fact
    return {root: [facts[k] for k in sorted(facts)] for root, facts in found.items()}


def _folding(pipeline: Pipeline, names: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    """Each fact folded over the study, as a channel of its one value (#466): from every
    sample's row where the samplesheet carries the fact, else from the channel the run measured
    it on. Only the steps that read a fold join it (`_with_folds`), so no other step waits for
    the study (final review I1). Returns each fold's channel by fact, and the lines defining
    them."""
    values, lines = {}, []
    for root, facts in sorted(_folds_of(pipeline).items()):
        channel = next((c for c in pipeline.channels if c.name == root), None)
        measured = {m.measurement for m in channel.meta_at_run} if channel else set()
        for fact in facts:
            if fact.using.value not in _FOLDS:
                raise ValueError(f"{fact.measurement}: no fold {fact.using!r}")
            if fact.folds in measured:
                members = f"{names.get(root, _channel_name(root))}.map {{ it[0].{fact.folds} }}"
            else:
                # One value per sample, its lanes counted once.
                members = (f"{SAMPLESHEET}.map {{ [ it.{SAMPLE_COLUMN}, it.comeni.{fact.folds} ] }}"
                           ".unique { it[0] }.map { it[1] }")
            name = f"ch_fold_{fact.meta_key}"
            lines.append(f"{name} = {members}.toList().map {{ vs -> def known = "
                         f"vs.findAll {{ it != null }}; [ {_FOLDS[fact.using.value]} ] }}")
            values[fact.measurement] = name
    return values, lines


def _with_folds(expression: str, facts, values: dict[str, str]) -> str:
    """`expression`'s items with each folded fact among `facts` joined into their `meta`."""
    for fact in facts:
        if fact.source is not AtRunSource.FOLDED or fact.measurement not in values:
            continue
        expression = (f"({expression}).combine({values[fact.measurement]}).map {{ it -> [ it[0] + "
                      f"[{fact.meta_key}: it[-1], comeni_from: (it[0].comeni_from ?: [:]) + "
                      f"[{fact.measurement}: 'folded']] ] + it[1..-2] }}")
    return expression


def _folded_call(step: Step, call: Call, values: dict[str, str]) -> Call:
    """A step reading a fold, with it joined into its first input's `meta`."""
    facts = [f for setting in step.settings if setting.at_run is not None
             for f in setting.at_run.facts]
    if not any(f.source is AtRunSource.FOLDED for f in facts):
        return call
    return call.with_arg(0, _with_folds(call.first, facts, values))


def _check_measuring(pipeline: Pipeline, branch: set[str], measured: dict[str, str]) -> None:
    """What would make a measured fact miss the step it is for, refused at emit (MD0330)."""
    for step in pipeline.steps:
        if step.id in branch and any(route(s.via).carried_in_meta and s.value is not None
                                     for s in step.settings):
            raise ValueError(coded(
                "MD0330", f"{step.id} measures a run-time fact and adds to `meta` itself, so "
                "its measurement would not match its input's `meta` — `mendel explain MD0330`."))
        for setting in (s for s in step.settings if s.at_run is not None):
            root = _meta_root(pipeline, step, _slot(setting.at_run.meta))
            channel = next((c for c in pipeline.channels if c.name == root), None)
            carried = {m.measurement for m in channel.meta_at_run} if channel else set()
            carried |= {f.measurement for f in _folds_of(pipeline).get(root, [])}
            # Every fact a step measures must be joined into the `meta` this step reads; a fact
            # from the samplesheet arrives on the row itself (#466).
            missing = [f.measurement for f in setting.at_run.facts
                       if f.source is not AtRunSource.CELL and f.measurement not in carried]
            if root is None or missing:
                raise ValueError(coded(
                    "MD0330", f"{step.id} is decided at run time, and its first input's `meta` "
                    f"does not carry {', '.join(missing) or 'its facts'}, so the setting would "
                    "read nothing — `mendel explain MD0330`."))
    seen: dict[tuple[str, str], str] = {}
    for channel in pipeline.channels:
        for m in channel.meta_at_run:
            key = (m.measured_at, m.measurement)
            if key in seen:
                raise ValueError(coded(
                    "MD0330", f"{m.measurement} is measured once, by {m.measured_at}, and two "
                    f"inputs carry it ({seen[key]}, {channel.name}): one of them could never "
                    "match its measurement — `mendel explain MD0330`."))
            seen[key] = channel.name


def _decided(pipeline: Pipeline, measured: dict[str, str],
             folds: dict[str, str] | None = None) -> list[str]:
    """Every run-time value the run used, per sample, beside its facts: what a setting became
    is recorded by the run itself, from the `meta` the step reads, not recomputed afterwards
    (#217)."""
    lines = []
    for step in pipeline.steps:
        for setting in sorted(step.settings, key=lambda s: s.name):
            if setting.at_run is None:
                continue
            meta = setting.at_run.meta
            root = _meta_root(pipeline, step, _slot(meta))
            channel = _with_folds(measured.get(root, _channel_name(root)), setting.at_run.facts,
                                  folds or {})
            expr = closure(setting.at_run, where=f"{step.id}.{setting.name}")
            # Each fact beside the value, with where it came from (#466): `fact=value:source`.
            facts = " + ".join(
                f"\"\\t{f.measurement}=${{{meta}.{f.meta_key}}}:"
                f"${{{meta}.comeni_from?.get('{f.measurement}') ?: "
                f"({meta}.{f.meta_key} == null ? 'missing' : 'measured')}}\""
                for f in setting.at_run.facts)
            lines.append(
                "if (params.outdir) {\n"
                f"        {channel}.map {{ {meta}, data -> \"${{{meta}.id}}\\t\" + "
                f"String.valueOf({expr}) + {facts} }}.collectFile(name: "
                f"'{outputs.decided_name(step.id, setting.name)}', "
                f"storeDir: \"${{params.outdir}}/{outputs.DECIDED}\", "
                "newLine: true, sort: true)\n"
                "    }"
            )
    return lines


def _calls(pipeline: Pipeline) -> list[str | Call]:
    """Every statement after the entry channels: the measuring branch first, on the raw
    inputs (only the rows that left a cell blank, where the samplesheet may state the fact);
    then the inputs joined with what it measured; then every other step reading the joined
    inputs; then the record of each run-time value (#217, #466). A pipeline that decides
    nothing in the run gets exactly its calls in step order, as before."""
    _check_cells(pipeline)
    branch = _measuring_branch(pipeline)
    if not branch:
        folds, folding = _folding(pipeline, {})
        _check_measuring(pipeline, branch, {})
        calls = {step.id: _folded_call(step, _call(pipeline, step, guard=False), folds)
                 for step in pipeline.steps}
        ordered, routed = _branched(pipeline, calls, set())
        return [*folding, *ordered, *_decided(pipeline, {}, folds), *routed]
    measured, joined, unstated, before = _joined(pipeline)
    folds, folding = _folding(pipeline, measured)
    joined = [*joined, *folding]
    _check_measuring(pipeline, branch, measured)
    first = [_measuring_call(pipeline, step, unstated) for step in pipeline.steps
             if step.id in branch]
    for step in pipeline.steps:
        if step.id in branch and step.sample_rules:
            # A measuring-branch step reads `meta` before any measurement is joined in, so a
            # rule on a sample's facts could read nothing there (Task 7 review).
            raise ValueError(coded(
                "MD0330", f"{step.id} checks per-sample rules and runs before the facts are "
                "measured — `mendel explain MD0330`."))
    # The guard goes on after the measured facts are joined back, so it reads them.
    samples = {f.describes for f in pipeline.sheet_facts}
    for step in pipeline.steps:
        root = next((c for c in pipeline.channels if c.name == _meta_root(pipeline, step)), None)
        if step.id in branch and step.guard is not None and root is not None \
                and root.type_id in samples:
            # A step only some samples take, read by a measurement, would take them all
            # (final review I3).
            raise ValueError(coded(
                "MD0330", f"{step.id} takes only some samples and a run-time measurement reads "
                "what it makes, so it would run on every sample — `mendel explain MD0330`."))
    # Each step's per-sample rules go on in `_branched`, after its branch's filter.
    calls = {step.id: _folded_call(step, _remeta(pipeline, step, branch, measured,
                                                 _call(pipeline, step, measured, guard=False)),
                                   folds)
             for step in pipeline.steps if step.id not in branch}
    rest, routed = _branched(pipeline, calls, branch)
    return [*before, *first, *joined, *rest, *_decided(pipeline, measured, folds), *routed]


def _token(contract_id: str) -> str:
    """A tool as the run writes it: its id within the substitutable class."""
    return contract_id.replace("/", ".").replace("@", ":")


def _tool_of(step: Step) -> str:
    """The tool each sample's facts send it to, as one expression over its `meta` (#466). A
    fallback still a question stops the run, as a stop does: a sample never vanishes."""
    lookup: AtRun = step.guard.lookup
    stop = lookup.fallback_is in (AtRunFallback.STOP, AtRunFallback.QUESTION)
    tokened = lookup.model_copy(update={
        "rows": [r.model_copy(update={"then": _token(r.then)}) for r in lookup.rows],
        "fallback": None if stop else _token(lookup.fallback),
        "fallback_is": AtRunFallback.STOP if stop else lookup.fallback_is,
    })
    return closure(tokened, where=f"{step.id}'s samples")


def _branched(pipeline: Pipeline, calls: dict[str, Call], measuring: set[str]
              ) -> tuple[list[Call], list[str]]:
    """The calls, with each sample sent down its own branch (#466): a guarded step the samples
    enter takes only those its tool's rows admit; a guarded step that does not carry them (an
    index) starts only once one of its samples arrives, and is called after what they come
    from. Also the record of each sample's tool. Without guards, the calls in step order."""
    by_id = {step.id: step for step in pipeline.steps}
    sample_types = {f.describes for f in pipeline.sheet_facts}

    def source_of(step: Step) -> Step | None:
        if not step.call or not step.call[0].ports:
            return None
        wiring = next(i for i in step.inputs if i.port == step.call[0].ports[0])
        return by_id[wiring.source.partition(".")[0]] if wiring.source else None

    def carries(step: Step) -> bool:
        root = _meta_root(pipeline, step)
        channel = next((c for c in pipeline.channels if c.name == root), None)
        return channel is not None and channel.type_id in sample_types

    entering, gated = [], []
    for step in pipeline.steps:
        if step.guard is None or step.id not in calls:
            continue
        upstream = source_of(step)
        if upstream is not None and upstream.guard is not None and upstream.id not in measuring:
            continue
        (entering if carries(step) else gated).append(step)
    if not entering and not gated:
        return [_guarded(s, calls[s.id]) for s in pipeline.steps if s.id in calls], []
    unfiltered = {step.id: calls[step.id].first for step in entering}
    after: dict[str, set[str]] = {}
    for step in entering:
        takes = ", ".join(f"'{_token(t)}'" for t in step.guard.takes)
        admits = f".filter {{ it -> def meta = it[0]; ({_tool_of(step)}) in [{takes}] }}"
        calls[step.id] = calls[step.id].wrap_first(admits)
    for step in gated:
        mine = [e for e in entering if set(e.guard.takes) & set(step.guard.takes)]
        if not mine:
            continue
        admitted = calls[mine[0].id].first
        for other in mine[1:]:
            admitted = f"({admitted}).mix({calls[other.id].first})"
        calls[step.id] = calls[step.id].wrap_first(
            f".combine(({admitted}).first().map {{ true }})"
            ".map { it.size() == 2 ? it[0] : it[0..-2] }.first()")
        after[step.id] = {s.id for e in mine if (s := source_of(e)) is not None}
    # Each step after its inputs, and an index after what its samples come from.
    order, done = [], set()
    waiting = [s for s in pipeline.steps if s.id in calls]
    while waiting:
        for step in waiting:
            needs = {maker for i in step.inputs for maker, _ in sources(i)}
            needs |= after.get(step.id, set())
            if not (needs & {s.id for s in waiting}):
                # A tool's per-sample rules read only the samples its branch admits (I1).
                order.append(_guarded(step, calls[step.id]))
                done.add(step.id)
                waiting.remove(step)
                break
        else:
            raise AssertionError("the steps' order has a cycle")
    routed, seen = [], set()
    for step in entering:
        if step.guard.lookup.rule in seen:
            continue
        seen.add(step.guard.lookup.rule)
        facts = " + ".join(
            f"\"\\t{f.measurement}=${{meta.{f.meta_key}}}:"
            f"${{meta.comeni_from?.get('{f.measurement}') ?: "
            f"(meta.{f.meta_key} == null ? 'missing' : 'measured')}}\""
            for f in step.guard.lookup.facts)
        # Recorded as the role's `tool`, beside the run-time settings: `decided/alignment.tool.tsv`.
        name = outputs.decided_name(step.guard.lookup.role, outputs.TOOL)
        routed.append(
            "if (params.outdir) {\n"
            f"        ({unfiltered[step.id]}).map {{ it -> def meta = it[0]; \"${{meta.id}}\\t\" + "
            f"String.valueOf({_tool_of(step)}) + {facts} }}.collectFile(name: '{name}', "
            f"storeDir: \"${{params.outdir}}/{outputs.DECIDED}\", newLine: true, sort: true)\n"
            "    }")
    return order, routed


def _guarded(step: Step, call: Call) -> Call:
    if not step.sample_rules:
        return call
    return call.wrap_first(_sample_guard(step))


def _measuring_call(pipeline: Pipeline, step: Step, unstated: dict[str, str]) -> Call:
    """A step of the measuring branch; a measurer of facts the samplesheet may state reads only
    the rows that left them blank (#466)."""
    call = _call(pipeline, step)
    root = _meta_root(pipeline, step)
    blank = unstated.get(root) if step.include.startswith(MEASURING) else None
    if blank is None:
        return call
    return call.wrap_first(f".filter {{ it -> {blank} }}")


def _remeta(pipeline: Pipeline, step: Step, branch: set[str], measured: dict[str, str],
            call: Call) -> Call:
    """A step whose first input comes out of the measuring branch never had the measured facts
    joined into its `meta`: they are joined back by sample id, so its lookup and the decided
    record read the same values (Task 6 review)."""
    if not step.call or not step.call[0].ports:
        return call
    wiring = next(i for i in step.inputs if i.port == step.call[0].ports[0])
    if wiring.source is None or wiring.source.partition(".")[0] not in branch:
        return call
    root = _meta_root(pipeline, step)
    channel = next((c for c in pipeline.channels if c.name == root), None)
    if channel is None or root not in measured or channel.grain is not Grain.SAMPLE:
        return call
    keys = ", ".join(f"'{m.meta_key}'" for m in channel.meta_at_run)
    merged = (f"({call.first}).map {{ it -> [it[0].id, it] }}"
              f".join({measured[root]}.map {{ meta, d -> "
              f"[meta.id, meta.subMap([{keys}, 'comeni_from'])] }}, failOnMismatch: true)"
              ".map { id, it, m -> [it[0] + m] + it[1..-1] }")
    return call.with_arg(0, merged)


def _check_cells(pipeline: Pipeline) -> None:
    """Every fact a run-time lookup reads from the samplesheet has its column (MD0335): without
    it every sample would read nothing and take the fallback (Task 5 review)."""
    columns = {f.measurement for f in pipeline.sheet_facts}
    for step in pipeline.steps:
        for setting in step.settings:
            if setting.at_run is None:
                continue
            # A folded fact reads the fact it folds, which needs its column unless the run
            # measures it (#466; final review I2).
            root = next((c for c in pipeline.channels
                         if c.name == _meta_root(pipeline, step)), None)
            measured = {m.measurement for m in root.meta_at_run} if root else set()
            read = [f.folds if f.source is AtRunSource.FOLDED else f.measurement
                    for f in setting.at_run.facts if f.source is not AtRunSource.MEASURED
                    and not (f.source is AtRunSource.FOLDED and f.folds in measured)]
            missing = [f for f in read if f not in columns]
            if missing:
                raise ValueError(coded(
                    "MD0335", f"{step.id}.{setting.name} reads {', '.join(missing)} from the "
                    "samplesheet, and the samplesheet has no such column — "
                    "`mendel explain MD0335`."))


def emit(pipeline: Pipeline) -> str:
    """`main.nf`, from one argument.

    No registry, no vocabulary, no measurements: everything they supplied is materialised on
    the `Pipeline`. That is what lets a laboratory regenerate a validated pipeline's Nextflow
    years later without the registry it was built against.
    """
    env = Environment(
        loader=FileSystemLoader(_TEMPLATES),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    nodes = [
        {"id": step.id, "process": step.process, "include": step.include}
        for step in pipeline.steps
    ]
    view, merging = form_of(pipeline).merging(pipeline)
    return env.get_template("main.nf.j2").render(
        nodes=nodes,
        entry_channels=_entry_channels(pipeline),
        guards=_run_guards(pipeline),
        calls=[*merging, *_crossing(view, _calls(view))],
    )


def entry_params(pipeline: Pipeline) -> list[str]:
    """The `params.<name>` a generated pipeline expects the laboratory to supply.

    The input form answers (`inputs.SampleInput.entry_params`): a samplesheet lists `input` in
    place of its per-sample channels' params (#484)."""
    return form_of(pipeline).entry_params(pipeline)


def _render_test_data(value: list[str]) -> str:
    # A44: a `params.x = "…"` assignment is Groovy, not data, and a double-quoted string is a
    # GString. `_render_literal` single-quotes and escapes, so a value here is inert text even
    # if one reached the emitter — `TestDataRef`'s validator is the primary gate, this is the
    # second. The generated stub-data literals (`${projectDir}/…`) are rendered elsewhere.
    if len(value) == 1:
        return _render_literal(value[0])
    return "[" + ", ".join(_render_literal(item) for item in value) + "]"


def test_profile_missing(pipeline: Pipeline, params: list[str] | None = None) -> list[str]:
    """The entry parameters whose type declares no public example, sorted; empty when the
    pipeline gets a `test` profile. `params` defaults to `entry_params(pipeline)`."""
    form = form_of(pipeline)
    wanted = entry_params(pipeline) if params is None else params
    return sorted(name for name in wanted if not form.declares_test_data(name, pipeline))


def _test_profile(pipeline: Pipeline, params: list[str]) -> list[str]:
    """A `test` profile, when every entry type declares where a public example lives.

    All or nothing. A partial `test` profile would fail at run time with a null parameter,
    which looks like a pipeline bug rather than a missing declaration.
    """
    by_param = {
        name: channel for channel in pipeline.channels for name in channel.params
    }
    missing = test_profile_missing(pipeline, params)
    if missing:
        return [
            "    // No `test` profile: these inputs declare no `test_data` in the",
            f"    // vocabulary — {', '.join(missing)}. Add one to make `--gate test` runnable.",
        ]
    form = form_of(pipeline)
    return [
        "    test {",
        SMOKE_LIMITS,
        "        // A smoke test on a small public dataset. It proves this pipeline runs",
        "        // end to end and produces output; it does not prove the analysis is",
        "        // correct, and it is not a substitute for the laboratory validating it.",
        "        // Pinned to a commit: a dataset that moves is one you cannot compare a",
        "        // result against next year.",
        # A form whose input is a file the profile cannot state (a samplesheet) names the one
        # the gate writes beside the workflow (`SampleInput.test_files`); the pipeline stays
        # free of data and of paths to data (invariant 15). A run-scoped reference gets its URL.
        *[
            f"        params.{name} = "
            + (form.test_param(name, pipeline) or _render_test_data(by_param[name].test_data))
            for name in params
        ],
        "    }",
    ]


def _at_run_fragment(step: Step, setting) -> str:
    """The setting's flag with its value from the lookup over `meta`, or nothing when the
    lookup gives nothing (an unanswered fallback and an undetermined fact) (#217)."""
    where = f"{step.id}.{setting.name}"
    expr = closure(setting.at_run, where=where)
    template = setting.template or "{value}"
    if template.count("{value}") != 1 or "${" in template:
        raise ValueError(coded(
            "MD0330",
            f"{where} is decided at run time and its template {template!r} does not hold "
            "`{value}` once, plainly — `mendel explain MD0330`."))
    before, _, after = template.partition("{value}")
    return (f"${{ ({expr}) == null ? '' : {_render_literal(before)} + ({expr}) + "
            f"{_render_literal(after)} }}")


def _ext_scope(step: Step, crosses: str | None = None) -> list[str]:
    """Every `ext.<key>` this step needs, composed.

    The contract's static flags first, then each routed setting in **name-sorted** order. With
    one setting that sort is unobservable, which is exactly why a test carrying one cannot see
    a sort bug — and byte-identical emission depends on it.

    A fragment mentioning `${…}` needs the task, so the whole key is emitted as a **closure**.
    Measured on Nextflow 25.10.4: a config GString is evaluated when the config is read, where
    no task exists, and `ext.args = "--rg ID:${meta.id}"` dies with `Unknown config attribute
    process.withName:FOO.meta.id`. A static fragment stays a plain single-quoted string, so a
    contract that needs no task keeps exactly the output it had.
    """
    fragments: dict[str, list[str]] = {}
    if step.ext_args.template:
        fragments.setdefault("args", []).append(step.ext_args.template)

    for setting in sorted(step.settings, key=lambda s: s.name):
        if setting.via is not Via.EXT:
            _decidable(step, setting)
            continue
        if setting.at_run is not None:
            fragments.setdefault(setting.key.value, []).append(_at_run_fragment(step, setting))
            continue
        if setting.value is None:
            # An unanswered tier-4 setting contributes nothing, and must not block the build.
            # Invariant 6 says tier 4 is always *flagged*, not that it is fatal — the pipeline
            # still runs and `needs_review()` still names it. Omitting the fragment also leaves
            # the module's own fallback in charge, which is the right answer: STAR builds its
            # default read-group line when nobody has said which platform this was.
            #
            # MD0201 is for a value that exists and cannot be carried, not for absence. Refusing
            # here made `mendel publish` exit 2 on the shipped spine.
            continue
        if setting.template is None:
            # A39: append the raw value; the single `_render_literal` at the join quotes it,
            # exactly as the templated branch inserts raw fragments. Rendering here as well
            # double-quoted it — `alpha` became `'\'alpha\''`, quotes and all. Bool lowercased
            # to match the templated branch, so `true` stays `true` rather than `True`.
            #
            # A55: and it is *checked*, which it was not. The join below turns any fragment
            # mentioning `${` into a closure Nextflow evaluates per task, so an unchecked raw
            # value here is arbitrary Groovy on the host, outside any container. `Setting`
            # refuses this at load (MD0221); this is the second layer, because
            # `model_construct` skips validators and the emitter must not assume the file it
            # was handed was validated.
            if not substitutable(setting.value):
                raise ValueError(
                    coded(
                        "MD0221",
                        f"{step.id}.{setting.name} is {setting.value!r} on an untemplated "
                        f"`ext.{setting.key.value}` route, so it would be written into Nextflow "
                    "config verbatim. Use letters, digits and _ . : + - only, or a number, or "
                    "true/false — `mendel explain MD0221`.")
                )
            raw = (
                str(setting.value).lower()
                if isinstance(setting.value, bool)
                else str(setting.value)
            )
            fragments.setdefault(setting.key.value, []).append(raw)
            continue
        if not substitutable(setting.value):
            raise ValueError(
                coded(
                    "MD0201",
                    f"{step.id}.{setting.name} is {setting.value!r}, which is outside the "
                    "substitutable class. Use letters, digits and _ . : + - only, or a number, or "
                "true/false. If your value legitimately needs a space or a slash, that is a "
                "case we assumed did not exist — please report it.")
            )
        rendered = (
            str(setting.value).lower()
            if isinstance(setting.value, bool)
            else str(setting.value)
        )
        fragments.setdefault(setting.key.value, []).append(
            setting.template.replace("{value}", rendered)
        )

    # Each pair's and each part's results under a name of its own, or publishing would overwrite
    # them (#466). A contract's own prefix is kept and suffixed (final review 4).
    suffix = (f"_${{meta.{crosses}.id}}" if crosses is not None else "") + (
        ".part${meta.part}" if step.parts is not None and step.parts.on else "")
    if suffix:
        own = fragments.get("prefix")
        fragments["prefix"] = [*own[:-1], own[-1] + suffix] if own else ["${meta.id}" + suffix]
    lines = []
    name = _render_process_name(step.process)
    for key in sorted(fragments):
        joined = " ".join(fragments[key])
        if "${" in joined:
            lines.append(f'    withName: {name} {{ ext.{key} = {{ "{joined}" }} }}')
        else:
            lines.append(f"    withName: {name} {{ ext.{key} = {_render_literal(joined)} }}")
    return lines


def _directive_scope(step: Step) -> list[str]:
    """Every `via: directive` setting this step carries — `withName: X { cpus = 12 }`.

    The setting name is one of `LEGAL_DIRECTIVES` (enforced at contract load by `MD0209`) and the
    value goes through `_render_literal`, which single-quotes a string and leaves a number bare —
    `cpus = 7`, `memory = '8.GB'`. An unanswered tier-4 setting contributes nothing, exactly as on
    the `ext` route: invariant 6 flags it, it does not block the build.
    """
    lines = []
    name = _render_process_name(step.process)
    for setting in sorted(step.settings, key=lambda s: s.name):
        if setting.via is not Via.DIRECTIVE:
            continue
        if setting.at_run is not None:
            value = _sized_at_run(step, setting)
        elif setting.value is None:
            continue
        elif setting.template is not None:
            value = _sized(step, setting)
        else:
            value = _render_literal(setting.value)
        lines.append(f"    withName: {name} {{ {setting.name} = {value} }}")
    return lines


def _container_scope(step: Step) -> list[str]:
    """The image a pinned contract names, by digest (#308). The vendored module's `main.nf`
    names the tag, and editing it would break its digest; Nextflow reads the config over the
    module's `container` statement, so this is what the run pulls. Docker refuses a digest that
    does not exist rather than falling back to the tag. An unpinned contract emits nothing and
    the module's own `container` stands, as before."""
    container = step.module.container
    if not container or "@sha256:" not in container:
        return []
    name = _render_process_name(step.process)
    return [f"    withName: {name} {{ container = {_render_literal(container)} }}"]


def _unit(step: Step, setting) -> tuple[str, str]:
    """The text around `{value}` in a sized directive's template (`'{value} GB'`), refused
    unless it is one `UNIT_TEMPLATES` allows: the contract checks it at load, and the emitter
    does not assume the file it was handed was validated (A55)."""
    unit = UNITS.get(setting.name)
    if unit is None or setting.template not in unit.templates:
        raise ValueError(coded(
            "MD0204", f"{step.id}.{setting.name} routes to a directive with template "
            f"{setting.template!r}, which is not a unit that directive takes."))
    before, _, after = setting.template.partition("{value}")
    return before, after


def _sized(step: Step, setting) -> str:
    """A sized directive known at build, growing on a retry as its label would (#509)."""
    before, after = _unit(step, setting)
    if isinstance(setting.value, bool) or not isinstance(setting.value, int | float):
        raise ValueError(coded(
            "MD0201", f"{step.id}.{setting.name} is {setting.value!r}; a sized directive "
            "takes a number."))
    return (f"{{ {UNITS[setting.name].nextflow_type}.of("
            f"{_render_literal(before + str(setting.value) + after)}) * task.attempt }}")


def _label_values(unit: Unit) -> str:
    """Each label's amount of `unit`'s directive, from `RESOURCE_LABELS`: what this config's
    `withLabel` blocks ask, so a fallback reads the same numbers rather than restating them."""
    pairs = []
    for label, directives in RESOURCE_LABELS:
        for directive in directives:
            found = re.match(unit.label_pattern(), directive)
            if found:
                pairs.append(f"{label}: {found.group(1)}")
    return "[" + ", ".join(pairs) + "]"


def _decidable(step: Step, setting) -> None:
    """MD0330 when a setting decided in the run routes where no task reads it, or to a
    directive with no unit (`Route.decided_at_run`)."""
    if setting.at_run is None or route(setting.via).decided_at_run(setting.template):
        return
    if route(setting.via).decided_at_run("{value}"):
        raise ValueError(coded(
            "MD0330", f"{step.id}.{setting.name} is decided at run time and routes to a "
            "directive with no unit; only a sized directive is decided in the run — "
            "`mendel explain MD0330`."))
    raise ValueError(coded(
        "MD0330",
        f"{step.id}.{setting.name} is decided at run time and routes through "
        f"`{setting.via.value}`; only an `ext` setting or a directive can read the "
        "measured fact from its task's `meta` — `mendel explain MD0330`."))


def _sized_at_run(step: Step, setting) -> str:
    """A sized directive decided in the run from the task's `meta` (#509). When the lookup gives
    nothing (an undetermined fact), the task asks what its label asks, the last matching label
    winning as among `withLabel` blocks, so it is never worse than without the rule."""
    _decidable(step, setting)
    unit = UNITS[setting.name]
    before, after = _unit(step, setting)
    expr = closure(setting.at_run, where=f"{step.id}.{setting.name}")
    kind = unit.nextflow_type
    return (f"{{ def v = ({expr}); v != null ? {kind}.of({_render_literal(before)} + "
            f"String.valueOf(v) + {_render_literal(after)}) * task.attempt : "
            f"{_label_values(unit)}.findAll {{ it.key in task.label }}"
            f".collect {{ {kind}.of(it.value + ' {unit.label_unit}') * task.attempt }}"
            ".with { it ? it[-1] : null } }")


SMOKE_LIMITS = (
    "        // A smoke profile runs tiny data, so it caps what the labels ask for. nf-core's\n"
    "        // own test config does exactly this. **A cap is not a request**: the process still\n"
    "        // asks for what its label says, and `resourceLimits` is Nextflow clamping it to\n"
    "        // what is here — which is why a real run gets its ceiling from `-c site.config`\n"
    "        // and never from the artifact.\n"
    "        process.resourceLimits = [ cpus: 4, memory: 12.GB, time: 1.h ]"
)
"""Without this the labels below stop every smoke run dead: `process_high` asks for 72 GB and
`STAR_GENOMEGENERATE` carries that label, so `mendel build --gate test` failed with
`Process requirement exceeds available memory -- req: 72 GB; avail: 31.3 GB`.

**Found by `make verify` rather than by thinking**, which is the reason `CLAUDE.md` names
`emit.py` as one of the six files where `make check` is not enough.
"""


RESOURCE_LABELS: list[tuple[str, list[str]]] = [
    ("process_single", ["cpus   = { 1                   }",
                        "memory = { 6.GB  * task.attempt }",
                        "time   = { 4.h   * task.attempt }"]),
    ("process_low", ["cpus   = { 2     * task.attempt }",
                     "memory = { 12.GB * task.attempt }",
                     "time   = { 4.h   * task.attempt }"]),
    ("process_medium", ["cpus   = { 6     * task.attempt }",
                        "memory = { 36.GB * task.attempt }",
                        "time   = { 8.h   * task.attempt }"]),
    ("process_high", ["cpus   = { 12    * task.attempt }",
                      "memory = { 72.GB * task.attempt }",
                      "time   = { 16.h  * task.attempt }"]),
    ("process_long", ["time   = { 20.h  * task.attempt }"]),
    ("process_low_memory", ["memory = { 1.GB   * task.attempt }"]),
    ("process_high_memory", ["memory = { 200.GB * task.attempt }"]),
]
"""What a labelled process asks for. **nf-core's `conf/base.config`, quoted rather than
invented** — every vendored module carries a `label 'process_*'` and this is the mapping the
ecosystem reads it against.

**A tier-2 convention**: a documented default, nobody's judgement, and it says so in the emitted
comment. Nextflow matches these against the label in the module's own `main.nf`, so this is the
one part of the config that needs to know nothing about which steps are in the pipeline.

**Why it is not optional.** Without it Nextflow reports `memory: null` for every task, which
makes the asked-versus-used comparison — the thing that catches an OOM before it happens, and
the thing over-allocation is measured with — a number against a blank. A pipeline that requests
nothing cannot be over-provisioned or under-provisioned. Found on 2026-08-24 by querying a real
run's spans and seeing one half of every pair empty.

**`task.attempt` is the multiplier and it is the point**: a retry asks for more than the try
that failed, which is what makes `errorStrategy` worth having.
"""


RETRY_ON_RESOURCE = [
    "    // Retry once on the exit codes that mean *not enough of something* — 137 is the OOM",
    "    // kill, 130-145 are the signals, 104 is a Slurm/LSF resource refusal. Anything else",
    "    // is a real failure and retrying it just costs time. nf-core's conf/base.config.",
    "    //",
    "    // **This is what makes `* task.attempt` above mean anything.** Without a retry the",
    "    // multiplier can never fire and the label's second attempt is decoration: a task",
    "    // killed for memory asks for the same amount again, forever.",
    "    errorStrategy = { task.exitStatus in ((130..145) + 104) ? 'retry' : 'finish' }",
    "    maxRetries    = 1",
]
"""A convention, and half of a pair: the labels say what a retry asks for and this is what
causes one. Emitting the first without the second is what shipped on 2026-08-24 for an hour —
found by a board panel that was empty because nothing in any run had ever reached attempt 2."""


PUBLISH_DIR = [
    "    // WHERE THE RESULTS GO. A CONVENTION, quoted from nf-core's own modules.config: one",
    "    // directory per process, named after the process, under whatever `params.outdir` is.",
    "    // It depends on no step — `task.process` is what Nextflow already knows — so this sits",
    "    // beside the labels rather than being emitted per `withName:`.",
    "    //",
    "    // **`params.outdir` is null in the artifact, and that is the whole design.** WHERE a",
    "    // laboratory keeps its results is a fact about a SITE, not about a pipeline — the same",
    "    // argument `process.resourceLimits` already makes about how big the machine is. A path",
    "    // baked in here would make `mendel emit` produce a different file per deployment, which",
    "    // breaks invariant 10 and invariant 13 at once. Wiener's launcher supplies it; a person",
    "    // running this by hand passes `--outdir`.",
    "    //",
    "    // `mode: 'copy'` rather than the default symlink: a link into a work directory that",
    "    // gets cleaned is a result that evaporates, and these are the files somebody keeps.",
    "    //",
    "    // `enabled` is an EXPRESSION and `path` is a CLOSURE, and the difference is not style:",
    "    // Nextflow evaluates `enabled` when it reads this file and never calls a closure given",
    "    // to it, so `enabled: { ... }` is an object that is merely truthy and publishes always.",
    "    // `path` is called per task, which is the only way it can see `task.process`.",
    "    publishDir = [",
    "        path:    { \"${params.outdir}/${task.process.tokenize(':').last().toLowerCase()}\" },",
    "        mode:    'copy',",
    "        enabled: params.outdir != null,",
    "    ]",
]
"""Every process publishes what it makes, under a directory named for the process.

**Until 2026-08-30 nothing did**, and a finished run left its outputs in `work/<hash>/` under
names nobody can read — which had blocked three separate screens by the time it was written:
the overview's *Results ready*, the run page's results link, and the loop's own ending. A grep
for `publishDir` across the whole repository returned one hit, in the list of directive names a
setting is *allowed* to route to.

**`enabled` is what keeps it honest when nobody said where.** `params.outdir` is `null` in the
artifact, so without the guard Nextflow would publish into a directory literally called `null`.
Absent is absent: no destination means nothing is published, not published somewhere wrong.

**It shipped as a closure first and published NOTHING, with all five processes green.**
`enabled: { params.outdir != null }` hands Nextflow a `Closure` where it expects a value; it is
never called. Found by running the stub gate and looking in `results/` rather than by reading the
config — every test passed, `nextflow config` printed the directive correctly, and the log said
nothing at all. A plain expression is evaluated when the config is read, and **a command-line
`--outdir` is visible by then**, which was the worry that made the closure look necessary. Both
branches were then checked against a real run: `--outdir` publishes, and no `outdir` leaves no
`results/` and no directory called `null`.
"""


def _label_scope() -> list[str]:
    # Publishing first, because it is what a reader of the emitted config wants to find and
    # because it is the one directive here that answers "where did my results go".
    lines = [
        *PUBLISH_DIR,
        "",
        "    // Resource requests by label, from nf-core's conf/base.config. A CONVENTION:",
        "    // every nf-core module declares `label 'process_*'` and this is what the",
        "    // ecosystem reads it against. Nextflow matches these against the module's own",
        "    // label, so nothing here depends on which steps this pipeline has.",
        "    //",
        "    // A site caps these with `process.resourceLimits` in its own config — how big",
        "    // the machine is, is not a fact about the pipeline.",
    ]
    lines += RETRY_ON_RESOURCE
    for label, directives in RESOURCE_LABELS:
        lines.append(f"    withLabel: {label} {{")
        lines += [f"        {directive}" for directive in directives]
        lines.append("    }")
    return lines


def _process_scope(pipeline: Pipeline) -> list[str]:
    """`ext.*` and directives per process, for modules that declare flags or carry settings."""
    blocks: list[str] = []
    crossed = crossed_steps(pipeline.steps, pipeline.channels)
    for step in pipeline.steps:
        blocks += _ext_scope(step, crosses=crossed.get(step.id))
        blocks += _directive_scope(step)
        blocks += _container_scope(step)
    return ["process {", *_label_scope(), *sorted(set(blocks)), "}", ""]


MEASURING = outputs.MEASURE_MODULES
"""Where every generated measuring step's module is staged (#465)."""


RUNTIME_SCOPE: dict[Runtime, tuple[str, ...]] = {
    Runtime.DOCKER: (
        "        docker.enabled = true",
        "        // Without this, containers write as root and the work directory",
        "        // cannot be deleted by the person who created it.",
        "        docker.runOptions = '-u $(id -u):$(id -g)'",
    ),
    Runtime.PODMAN: ("        podman.enabled = true",),
    Runtime.SINGULARITY: (
        "        singularity.enabled = true",
        "        singularity.autoMounts = true",
    ),
    Runtime.APPTAINER: (
        "        apptainer.enabled = true",
        "        apptainer.autoMounts = true",
    ),
}
"""Each container runtime's profile, as every emitted `nextflow.config` declares it: the names
Wiener asks for (`comeni_core.runtime`, audit 5). A runtime with no scope here fails to emit."""


def emit_config(pipeline: Pipeline) -> str:
    """`nextflow.config` for the generated pipeline.

    Every input parameter defaults to `null`: the pipeline describes a shape and the laboratory
    supplies the data at run time, which is invariant 15 surviving into the configuration as
    well as the workflow.
    """
    params = entry_params(pipeline)
    lines = [
        "// Generated by Mendel. Do not edit by hand — edit the goal and recompile.",
        "",
        # The Nextflow its directives and closures were checked on, as a minimum (#308): `!`
        # makes an older one refuse to start rather than warn. Not exact: a laptop and Wiener's
        # image run different releases.
        "manifest {",
        f"    nextflowVersion = '!>={NEXTFLOW_VERSION}'",
        "}",
        "",
    ]
    if any(step.include.startswith(MEASURING) for step in pipeline.steps):
        # A measuring step's runner is a module binary in its own `resources/usr/bin` (#465);
        # Nextflow stages it into the task only with this switched on. Emitted only then, so a
        # pipeline that measures nothing keeps exactly the config it had.
        lines += ["nextflow.enable.moduleBinaries = true", ""]
    lines += ["params {"]
    lines += [f"    {name} = null" for name in params]
    # **After the entry params, and outside their loop.** `outdir` is not an entry channel — it
    # is where results go, which is a site fact — so it must not join the loops below that give
    # every entry param a stub file and a test URL. Emitted last so the diff against a
    # pre-2026-08-30 config is one line in one place.
    lines += ["    outdir = null"]
    lines += ["}", ""]
    lines += _process_scope(pipeline)
    lines += ["profiles {", "    stub_data {", SMOKE_LIMITS]
    for name in params:
        pattern = (form_of(pipeline).stub_param(name, pipeline)
                   or f'"${{projectDir}}/stub-data/{name}.txt"')
        lines.append(f"        params.{name} = {pattern}")
    lines += ["    }"]
    lines += _test_profile(pipeline, params)
    for runtime in Runtime:
        lines += [f"    {runtime.value} {{", *RUNTIME_SCOPE[runtime], "    }"]
    lines += [
        # **Executors, and they are a function of nothing.**
        #
        # The executor must not enter `pipeline.yml`
        # or `main.nf`, because a pipeline that differed per deployment target would break
        # invariant 10 and invariant 13 at once — and would make `Pipeline.emitted`'s digests
        # depend on a deployment choice, so `mendel emit` could not reproduce the file it is
        # handed. Every pipeline therefore carries all three whether or not anyone selects
        # one, the same posture `docker` and `singularity` already take.
        # `emit_config` takes one parameter and a test holds it there.
        #
        # Nextflow does the actual work: same workflow, same modules, same containers, and
        # the backend is configuration. What Mendel cannot know is the *site* — a queue name,
        # a storage class, a role ARN, where `workDir` lives — so each profile names what it
        # still needs and Nextflow layers `-c site.config` over the top. §5.
        "    local {",
        "        process.executor = 'local'",
        "    }",
        # `k8s` is also the name of a Nextflow config SCOPE — `k8s { namespace, ... }` — so a
        # profile called `k8s` that sets `k8s.*` inside itself reads like a recursion and is
        # not one. Kept anyway: `-profile k8s` is what somebody will type, and the alternative
        # is teaching a second word for one thing. This comment is the mitigation. A169.
        "    k8s {",
        "        process.executor = 'k8s'",
        "        // Needs site facts this file cannot know: a namespace, a service account,",
        "        // and the storage claim that backs workDir. Supply them with",
        "        //     nextflow run . -profile k8s,docker -c site.config",
        "    }",
        "    awsbatch {",
        "        process.executor = 'awsbatch'",
        "        // Needs site facts this file cannot know: process.queue, aws.region, and a",
        "        // workDir on S3 — Batch has no shared filesystem. Supply them with",
        "        //     nextflow run . -profile awsbatch,docker -c site.config -w s3://<bucket>/work",
        "    }",
        "}",
        "",
    ]
    return "\n".join(lines)
