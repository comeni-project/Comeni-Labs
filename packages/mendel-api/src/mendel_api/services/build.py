"""A resolved pipeline, laid out, ready for a canvas.

**Composes what phases 0 and 1 built and adds nothing of its own.** `orchestrate.build` resolves
without touching disk; `layout.of` places the nodes deterministically. This service exists to put
them together and to say what the provenance bar shows.

**The canvas opens on a goal, not on a stored pipeline.** Nothing persists one, and 3C is not the
phase to add a table: `pipeline.yml` is already the save file — the artifact on disk *is* the
payload — and inventing a second home for it to make a screen easier is a decision that should
wait until something needs it. A goal goes in, a pipeline comes back, nothing is written.

**Cached on the goal, because a resolve is not free.** ~0.4s cold against this registry, and the
operator's stated floor is half a second for anything done in a browser. The key is the goal's
JSON plus the registry digest, so editing either invalidates it and there is no hand-written
expiry to get wrong — the same shape `services/registry.py` uses.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from comeni_core.artifact.questions import open_questions
from comeni_core.declared.constraints import (
    RULE_SHAPES,
    Setup,
    condition_words,
    evaluate,
    group_sentence,
    sentence,
)
from comeni_core.goal.premise import PremiseRecord
from comeni_core.plan.tiers import PremiseOrigin
from comeni_core.spell.routes import OMITTABLE
from mendel_compiler import layout, orchestrate, pipeline_file
from mendel_resolver.goal import Goal
from pydantic import BaseModel, computed_field, model_validator

from mendel_api.services import registry
from mendel_api.settings import registry_roots, settings

# The five-module RNA-seq spine. **The screen has to open on something** and nothing can author a
# goal until the prompt door exists, which is after #69 — so until then this is what a person
# sees first, and it is a real build rather than a fixture.
#
# Its path is `settings.example_goal` and not a constant here: a bare relative path resolves
# against the process's working directory, which is the repository root under pytest and `/app`
# in a container. That difference is a 500 that no test in this file could have caught.


class Point(BaseModel):
    x: int
    y: int


class PlacedNode(BaseModel):
    id: str
    rank: int
    order: int
    x: int
    y: int
    width: int
    height: int
    tier: int


class PlacedWire(BaseModel):
    from_node: str
    from_port: str
    to_node: str
    to_port: str
    type_id: str
    points: list[Point]
    label_at: Point


class Placement(BaseModel):
    nodes: list[PlacedNode]
    wires: list[PlacedWire]
    width: int
    height: int


Evidence = Literal["measured", "read_by_ai", "not_measured"]


def evidence_of(premise: list[PremiseRecord]) -> Evidence | None:
    """The weakest fact a decision rested on decides what it may be called (#397)."""
    if not premise:
        return None
    origins = {record.origin for record in premise}
    if origins == {PremiseOrigin.MEASURED}:
        return "measured"
    if origins <= {PremiseOrigin.MEASURED, PremiseOrigin.MODEL_READ}:
        return "read_by_ai"
    return "not_measured"


class DomainView(BaseModel):
    """What values a setting accepts, so the card can render the right control.

    `dashboard.md` §5: *parameters with alternatives render as a `<select>`; free values as an
    input*. Without this the browser cannot tell one from the other and every setting is a text
    box — including `index_format`, whose two legal values are `bai` and `csi`.

    `None` on a setting means the contract declares no domain, which is legal and is what most
    contracts say. A param whose legal values genuinely cannot be enumerated — `seq_platform`,
    deliberately — declares none, and gets a free input.
    """

    kind: str
    values: list[str] = []
    minimum: float | None = None
    maximum: float | None = None


class AtRunFactView(BaseModel):
    """One fact a run-time setting reads, and where each sample's value comes from (#466)."""

    fact: str
    source: Literal["cell", "measured", "cell_or_measured"]
    said: str
    """`from the samplesheet`, `measured in the run`, or `from the samplesheet, measured in the
    run where left blank`."""
    measured_by: str | None


class AtRunView(BaseModel):
    """A setting decided at run time, as the card shows it before the run (#217, #466): the
    facts it reads and where they come from, every row as a line, and what it is when no row
    applies."""

    facts: list[AtRunFactView]
    rule: str
    rows: list[str]
    """`strandedness is reverse and read_length >= 70 → 10`, or `genome_length → log2 → ÷ 2 →
    − 1 → at most 14 → round`."""
    fallback: str | None
    """Rendered; `None` when there is no value: the tool's own, a stop, or a question open."""
    fallback_is: Literal["value", "tool", "question", "stop"]
    fallback_reason: str


_STEP_WORDS = {"add": "+ {}", "subtract": "− {}", "multiply": "× {}", "divide": "÷ {}",
               "at_most": "at most {}", "at_least": "at least {}", "log2": "log2",
               "round": "round"}

_SAID = {"cell": "from the samplesheet", "measured": "measured in the run",
         "cell_or_measured": "from the samplesheet, measured in the run where left blank"}


def _number(value) -> str:
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)


def _condition_words(condition) -> str:
    fact, test = condition.fact, condition.test.value
    shown = ", ".join(_number(o) for o in condition.operand)
    return {"present": f"{fact} is known", "absent": f"{fact} is not known",
            "in": f"{fact} in {shown}", "==": f"{fact} is {shown}",
            "!=": f"{fact} is not {shown}"}.get(test, f"{fact} {test} {shown}")


def _row_line(row) -> str:
    when = " and ".join(_condition_words(c) for c in row.when) or "any sample"
    if row.takes is None:
        return f"{when} → {_number(row.then)}"
    chain = " → ".join(_STEP_WORDS[s.op.value].format(_number(s.by)) for s in row.transform)
    return f"{when} → {row.takes}" + (f" → {chain}" if chain else "")


def at_run_view(at_run) -> AtRunView | None:
    if at_run is None:
        return None
    return AtRunView(
        facts=[AtRunFactView(fact=f.measurement, source=f.source.value, said=_SAID[f.source.value],
                             measured_by=f.measured_by) for f in at_run.facts],
        rule=at_run.rule,
        rows=[_row_line(row) for row in at_run.rows],
        fallback=None if at_run.fallback is None else str(at_run.fallback),
        fallback_is=at_run.fallback_is,
        fallback_reason=at_run.fallback_reason,
    )


class GuardView(BaseModel):
    """The samples a step takes when each sample's tool is chosen per sample (#466): the
    tools whose samples come here, in a sentence, and the rule as the card shows a lookup."""

    tools: list[str]
    samples: str
    """`samples where read_length >= 70`, with `, and any sample no row covers` when this
    branch's tool is the fallback."""
    lookup: AtRunView


class PartsView(BaseModel):
    """A step that can run on parts of each sample (#466): whether it does, the tools that split
    and merge, and why. Shown whether it is on or kept whole, so the card offers the switch."""

    on: bool
    splitter: str
    mergers: list[str]
    because: str


def parts_view(parts) -> PartsView | None:
    if parts is None:
        return None
    return PartsView(on=parts.on, splitter=parts.splitter, because=parts.because,
                     mergers=sorted({m.contract for m in parts.mergers}))


def guard_view(guard) -> GuardView | None:
    if guard is None:
        return None
    lookup = guard.lookup
    taken = [" and ".join(_condition_words(c) for c in row.when) or "any sample"
             for row in lookup.rows if row.then in guard.takes]
    samples = "samples where " + " or ".join(dict.fromkeys(taken)) if taken else "no sample"
    if lookup.fallback in guard.takes:
        samples += ", and any sample no row covers"
    return GuardView(tools=list(guard.takes), samples=samples, lookup=at_run_view(lookup))


class Standing(StrEnum):
    """How one value stands, said once, here: the step card, the totals, the pipeline file and
    the tool form all read it rather than working it out again (audit 4, X12). In card order."""

    OPEN = "open"
    OPTIONAL = "optional"
    MEASURED = "measured"
    READ = "read"
    SETTLED = "settled"

    @property
    def heading(self) -> str:
        return _HEADINGS[self]


_HEADINGS = {
    Standing.OPEN: "Needs you",
    Standing.OPTIONAL: "Optional to answer",
    Standing.MEASURED: "Measured",
    Standing.READ: "Read from your data by the AI",
    Standing.SETTLED: "Settled by a rule",
}


def standing_of(*, tier: int, optional: bool, evidence: str | None, open: bool) -> Standing:
    """A value needs the person when the open questions list it; an optional one left unset keeps
    the tool's own behaviour; a rule's value is measured or read by the evidence it read, never by
    its tier (#397, #268); everything else is settled."""
    if open:
        return Standing.OPEN
    if tier == 4 and optional:
        return Standing.OPTIONAL
    if tier == 3 and evidence == "measured":
        return Standing.MEASURED
    if tier == 3 and evidence == "read_by_ai":
        return Standing.READ
    return Standing.SETTLED


class SettingGroup(BaseModel):
    """One group of a step's values on its card, with its heading."""

    standing: Standing
    heading: str
    names: list[str]


def groups_of(settings: list[tuple[str, Standing]]) -> list[SettingGroup]:
    """Every standing's group, in card order, with the names of the values that stand so. A group
    may be empty: a value the person answers on the card joins the settled group."""
    return [SettingGroup(standing=s, heading=s.heading,
                         names=[name for name, standing in settings if standing is s])
            for s in Standing]


class SettingView(BaseModel):
    """One resolved parameter, as the settings card needs it.

    **Editable since Plan 3E.** It was read-only in 3C, and the field was absent rather than
    disabled on the argument that a box which looks typeable and discards what you type is worse
    than a value that says it is a record. That was right while nothing persisted an edit;
    `DraftParam` is now somewhere to put the answer.
    """

    name: str
    value: str | None
    """Rendered, not raw — `None` is a value that was never settled and shows as `—`."""
    via: str
    tier: int
    reason: str
    domain: DomainView | None = None
    """What this setting accepts. `None` means the contract declares no domain — a free input."""

    because: str = ""
    """The contract author's own note on the default. Distinct from `reason`, which is why THIS
    pipeline got this value: `because` survives even when a rule or a person overrode it, so a
    reader can see what the convention was that they departed from."""
    explain: str = ""
    """What the setting is, in one line (the registry's `explain`), shown behind a (?)."""

    axis_reason: str
    """Why this parameter is being decided at all, as distinct from why it got this answer.
    Plan 1.14 split them because one field was answering both, which is how the registry came to
    cite the STAR paper as the reason HISAT2 was chosen."""

    open: bool = False
    """Whether it still needs the person (`comeni_core.artifact.questions`): what the canvas,
    the run sheet and the agent all ask, so none of them works it out again."""
    premise: list[str] = []
    """The facts this decision rested on, each as its own sentence.

    **`PremiseRecord.prose()`, not the record.** That method exists because spec §6.1 says no
    structured value is a reader's only account of itself, and it puts the VALUE first — what a
    reviewer checks against the sample sheet — and the ORIGIN second — what tells them whether
    checking is worth the time. `read_length is 150, measured` versus `strandedness is reverse,
    asserted, not measured` is the whole difference, and it is the difference the card exists to
    show.

    **This is what tier 3 is yellow FOR.** `CLAUDE.md`: *yellow means the machinery worked, check
    the premise* — and until Plan 4 phase 3b the card said a rule matched and never said what it
    matched on, so there was nothing to check. Empty for tiers 1, 2 and 4, which rest on no
    measurement.
    """
    optional: bool = False
    """Whether leaving this setting unanswered leaves the tool its own behaviour (`OMITTABLE`).
    An optional open value stays tier 4 and flagged, but does not stop a run (#384)."""
    at_run: AtRunView | None = None
    """Decided at run time from a fact the pipeline measures (#217); `value` is its fallback."""
    standing: Standing = Standing.SETTLED
    """How this value stands (`standing_of`): what every screen groups and counts it by."""
    evidence: Evidence | None = None
    """How good the facts a rule read were (#397), from `premise`'s records: *measured* only when
    every one was measured. `None` when no rule read anything. The interface counts and names a
    tier-3 value by this, never by its tier: tier 3's premise may be typed (#268)."""


class PortView(BaseModel):
    """One port of a step, as the canvas draws it.

    **A port is a dot** — `dashboard.md` §3, which records that a five-shape family code was
    removed because *an encoding that needs its legend on screen at all times is a lookup rather
    than an encoding*. Two channels survive because each is binary and each means something a
    reader acts on: **hollow** when a required input is unmet, **doubled** when it accepts many.
    The type is text, on hover.
    """

    name: str
    type_id: str
    """The connected type; empty for an input that accepts several (#464) with nothing
    connected yet, whose types are in `accepts`."""
    accepts: list[str] = []
    """The types an input with `accepts` takes, in the contract's order of preference."""
    side: str
    """`in` or `out`."""
    optional: bool = False
    """An input the tool can run without (#460). Drawn dashed: hollow already means a required
    input nothing feeds."""
    state: str | None = None
    """An optional input's state, `off`, `optional` or `required`; none for any other port."""
    reason: str | None = None
    """Why it is in that state, and who set it, in a sentence."""
    adds: list[str] = []
    """The outputs written only with this input: what switching it on gives."""
    only: str | None = None
    """When an output is written, if not always: "only with fasta"."""
    met: bool
    """False when nothing in this pipeline feeds it — the hollow dot. Always true for an
    output, which cannot be unmet."""
    states: list[str] = []
    """The states this port asks for, or produces. **Sorted**, because a `frozenset` has no
    stable order and this reaches a canvas that must be byte-identical between renders — the
    same reason `IREdge.states` carries a `field_serializer`.

    **Added for the port picker**, Plan 4 phase 3b. Without it the picker can only ask *what
    produces a BAM*, and the answer to that is three contracts; featureCounts asks for
    `alignment.bam::coordinate_sorted` and the answer to THAT is one. The states are the
    difference between a filtered list and an answer, which is the whole point of the picker.

    An input declaring alternatives reports the **conventional** one — `alternatives()[0]`, the
    contract author's own first choice, which is the same convention the compatibility index's
    `requires` ordering carries.
    """
    gathers: bool = False
    """Whether this input takes **the whole channel in one invocation** — `.collect()`. The wide
    port the collection grammar draws a converging ribbon into. Read from `Step.inputs`, where the
    contract's `cardinality: "*"` was materialised; never re-derived from a type name here."""
    blocked_by: str | None = None
    """For an optional input that is off: the input in use whose rule forbids switching it on."""
    brings: list[str] = []
    """For an optional input: the optional inputs switching it on switches on too (its rules)."""
    needs: list[str] = []
    """What a rule says it needs, when it is used."""
    needed_by: list[str] = []
    """The inputs a rule says need it."""
    not_with: list[str] = []
    """The inputs a rule says it cannot be used with."""


class ModuleView(BaseModel):
    """A contract the left panel offers, for dragging onto the canvas.

    **Every landed contract, not only the ones in this pipeline.** The first cut of the builder
    listed the pipeline's own steps, which is a table of contents rather than a picker — you
    cannot drag a module in from a list that only contains what is already there.

    **There is no description, and the registry has nowhere to put one.** `ModuleContract` has no
    `summary` field and `priority_because` is empty on all twelve shipped contracts, so the card
    shows what a contract actually knows: its roles, what it needs, what it makes, and its
    container. The prose the design's card shows would need a registry schema change — issue #78.
    """

    contract_id: str
    tool: str
    process: str
    roles: list[str]
    needs: list[str]
    makes: list[str]
    container: str


class InputRule(BaseModel):
    """One of the tool's rules between its inputs and settings (#460, #511), said in words, with
    whether this step as it is set up breaks it — so the Step tab can lay optional inputs out by
    what they need, block and come in groups of."""

    kind: Literal["requires", "forbids", "one_of", "any_of", "all_or_none"]
    when: list[str] = []
    """The inputs or settings the rule is on; none for a rule that always holds."""
    names: list[str]
    """What it requires or forbids, or a group's members."""
    says: str
    """The rule as a person reads it, with its reason."""
    applies: bool = False
    """Its condition holds for this step as it is set up."""
    broken: bool = False
    """This setup breaks it at every run: what it needs is off, or what it forbids is on."""
    at_run: bool = False
    """Only each run (or each sample) can settle it: an input it reads may be left empty."""

    @computed_field
    @property
    def heading(self) -> str | None:
        """A group's heading on the Step tab (*Pick exactly one*); none for a rule between two
        inputs (`RuleShape.heading`)."""
        return RULE_SHAPES[self.kind].heading

    @computed_field
    @property
    def control(self) -> str | None:
        """How a group's members are set (`one`, `any`, `all`); none for a rule between two."""
        return getattr(RULE_SHAPES[self.kind], "control", None)

    @computed_field
    @property
    def tag(self) -> str:
        """The rule, broken, in a few words on the step's card."""
        return RULE_SHAPES[self.kind].tag(self.names)


def ports_with_rules(ports: list[PortView], rules: list[InputRule]) -> list[PortView]:
    """Each optional input with what the tool's rules mean for it (audit 4, X19): what blocks it,
    what switching it on brings, what it needs, what needs it and what it cannot be used with.
    The Step tab draws these; it works none of them out."""
    by_name = {p.name: p for p in ports if p.side == "in" and p.optional}

    def in_use(name: str) -> bool:
        port = by_name.get(name)
        return port is not None and (port.met or port.state in ("optional", "required"))

    def facts(port: PortView) -> PortView:
        if port.name not in by_name:
            return port
        shapes = [(RULE_SHAPES[r.kind], r) for r in rules]
        blocked = None if in_use(port.name) else next(
            (b for shape, r in shapes if (b := shape.blocks(r.when, r.names, port.name, in_use))),
            None)
        brings = [n for shape, r in shapes for n in shape.brings(r.when, r.names, port.name)
                  if n in by_name]
        said = lambda ask: list(dict.fromkeys(  # noqa: E731 — one question, asked of each rule
            n for shape, r in shapes for n in getattr(shape, ask)(r.when, r.names, port.name)))
        return port.model_copy(update={
            "blocked_by": blocked, "brings": list(dict.fromkeys(brings)),
            "needs": said("needs"), "needed_by": said("needed_by"), "not_with": said("not_with")})

    return [facts(p) for p in ports]


class StepView(BaseModel):
    """One step, as a canvas needs it — **not the whole `Step`.**

    A `Step` carries its module digest, its container and its include path, none of which a node
    on a canvas draws. Sending them anyway would make the payload three times the size for a
    screen that shows a name and a tier.
    """

    id: str
    process: str
    contract_id: str
    does: str | None = None
    """What the step does, in a few words: its first role's label (*Align reads*)."""
    measures: bool = False
    """Its job is measurement: it reads a fact for another step, and hangs under its source."""
    runs: Literal["once", "per_item"] = "once"
    """Whether this step runs once for the run, or once per item — `runs 12×` against `runs once`.

    **Derived here, from the artifact, and nowhere else.** A step runs per item when any input it
    does not gather is fed by a sample-scoped channel or by a step that itself runs per item. That
    is the propagation Nextflow performs; doing it in the browser would be a second implementation
    of which parts of a pipeline multiply, from data the browser only half has.
    """
    tier: int
    reason: str
    open: bool = False
    """Whether which tool it runs still needs the person."""
    ports: list[PortView]
    """**Every port, not only the connected ones.** A wire is drawn from the layout; a port is
    drawn on the node whether anything reaches it or not — an unmet input is exactly the thing a
    reader needs to see, and it has no wire by definition."""
    checked_per_sample: list[str] = []
    """The tool's rules each sample's facts settle (#466): a sample breaking one stops the run
    before this step runs."""
    takes_samples: GuardView | None = None
    """Which samples this step takes, when each sample's tool is chosen per sample and only
    some come here (#466); `None` when every sample does."""
    parts: PartsView | None = None
    """Whether this step runs on parts of each sample, and the switch's state (#466); `None`
    for a step that cannot."""
    settings: list[SettingView]
    rules: list[InputRule] = []
    """The tool's rules between its inputs and settings, and how this setup stands with each."""
    """**The parameters themselves, not a count.** A node shows `N settings` from `len()`; the
    card needs the rows, and a second request to fetch them would make opening a card a network
    round trip for data the build already had in hand."""
    groups: list[SettingGroup] = []
    """The card's groups of `settings`, by standing (`groups_of`), filled from them."""

    @model_validator(mode="after")
    def _grouped(self) -> "StepView":
        self.groups = groups_of([(v.name, v.standing) for v in self.settings])
        return self


class ChannelView(BaseModel):
    """One channel the pipeline reads from outside, as the canvas draws it.

    ═══ THE SEAM SPEC §12.3 FOUND, AND WHY IT IS A TASK ══════════════════════════════════════

    §0's finding was that **the canvas already disagreed with the artifact**: it derived one
    socket per unwired *port* — five on the spine, three of them `annotation.gtf` — while
    `goal_of` deduplicated by type and the emitted workflow had one `params.gtf`. Nothing was
    wrong on screen until somebody tried to name them.

    Part A fixed the registry and Part B fixes the resolver, and **nothing said the API
    changed** — so `Sources.entryChannels()` in the browser would have gone on computing its own
    answer from unwired ports, and the canvas and the resolver would disagree *again*, in a new
    way, because now there genuinely are named channels for it to disagree with.

    So the browser stops deriving and starts reading. `entryChannels` is **deleted**, not left
    beside this: two derivations of one fact is the defect this whole plan started from, and
    keeping the old one "for now" is how it survives.

    **It is also what makes phase 3's split/merge possible at all** — you cannot split a thing
    that is recomputed from scratch on every render.
    """

    name: str
    """The channel's own id — `gtf`, `gtf_2`. Derived; see `Channel.name`."""
    grain: Literal["study", "sample"] = "sample"
    """How many times it delivers: once for the study, or once per item. `Channel.grain`, as the
    artifact materialised it — the difference between one stroke and a ribbon on the canvas."""
    count: int | None = None
    """How many items, **only when a measurement said so** — `n_samples` in the goal's profile,
    for a sample-scoped channel. `None` means nobody counted, and the canvas says `×N items`
    rather than inventing a number."""
    param: str
    """The hole a laboratory fills: `params.<param>`. Not always the name — `fastq.reads` is
    named `reads` and reads `params.input`."""
    type_id: str
    states: list[str] = []
    """What the first port reading this channel asks for, so a socket can show
    `annotation.gtf[…]` the way a port does. Empty where nothing is required."""
    ports: list[str]
    """`<node>.<port>`, every port this channel feeds. **This is what the canvas draws against**
    — a socket is placed relative to a consumer, so a channel with no ports has nowhere to go,
    and a channel with three is drawn once rather than three times. That difference is the
    whole of §0."""


class BuiltPipeline(BaseModel):
    steps: list[StepView]
    channels: list[ChannelView]
    """What this pipeline reads from outside. **The server's answer, not the browser's** — see
    `ChannelView`."""
    layout: Placement
    provenance: dict[str, int]
    """Tier → how many steps exited at it. **Keyed by string** because JSON object keys are
    strings and a client that has to parse `"3"` back to `3` will do it once, whereas one that
    trusts an integer key silently gets a string anyway."""
    settled_share: float
    """The share of steps that exited at tier 1 or 2 — *settled without judgement*.

    **Tier 3 is not in it.** A rule matched measured data, which `CLAUDE.md` calls yellow for a
    reason: the machinery worked, check the premise. Counting it as settled would make the
    headline the one dishonest number on the screen.
    """
    needs_review: list[str]
    """Step ids that exited at tier 4. Invariant 6 — flagged always."""


def _contract(layers, contract_id: str):
    """A tool's contract; `None` for one this registry no longer has, which the file of an earlier
    run may name."""
    try:
        return layers.routing.get(contract_id)
    except KeyError:
        return None


def _param(layers, contract_id: str, name: str):
    contract = _contract(layers, contract_id)
    return next((p for p in contract.params if p.name == name), None) if contract else None


def _domain(layers, contract_id: str, name: str) -> DomainView | None:
    param = _param(layers, contract_id, name)
    if param is None or param.domain is None:
        return None
    return DomainView(
        kind=str(param.domain.kind),
        values=list(param.domain.values),
        minimum=param.domain.minimum,
        maximum=param.domain.maximum,
    )


def _explain(layers, contract_id: str, name: str) -> str:
    param = _param(layers, contract_id, name)
    return param.explain if param else ""


def _because(layers, contract_id: str, name: str) -> str:
    param = _param(layers, contract_id, name)
    return param.because if param else ""


def _only_with(when: dict | None) -> str | None:
    """A condition in a few words: `{given.fasta: present}` reads "only with fasta", and
    `{type.reads: alignment.cram}` "only with reads as alignment.cram" (#464)."""
    if not when:
        return None
    return "only with " + condition_words(when)


def _connected_type(pipeline, layers, step, port) -> str:
    """The type connected to `port`: its own, or for an input with `accepts` whichever one its
    channel or upstream output carries (#464)."""
    if port.type_id:
        return port.type_id
    wiring = next((i for i in step.inputs if i.port == port.name), None)
    if wiring is not None and wiring.channel is not None:
        return next((c.type_id for c in pipeline.channels if c.name == wiring.channel), "")
    if wiring is not None and wiring.source is not None:
        node, _, output = wiring.source.partition(".")
        upstream = next((s for s in pipeline.steps if s.id == node), None)
        if upstream is not None:
            maker = _contract(layers, upstream.module.contract_id)
            return next((o.type_id for o in (maker.produces if maker else [])
                         if o.name == output), "")
    return ""


def _plain(said: str) -> str:
    return said.replace("`", "")


def rules_of(step, contract) -> list[InputRule]:
    """Each of the tool's rows and groups, evaluated alone over this step's setup: required inputs
    and those switched on are given, an input each run may leave empty is unknown."""
    if contract is None or not (contract.constraints or contract.groups):
        return []
    states = {r.port: r.state.value for r in step.input_states}
    setup = Setup(
        given=frozenset({p.name for p in contract.consumes if p.required}
                        | {p for p, v in states.items() if v == "required"}),
        unknown=frozenset(p for p, v in states.items() if v == "optional"),
        params={x.name: x.value for x in step.settings},
    )
    bare = contract.model_copy(update={"constraints": [], "groups": []})
    base = set(evaluate(bare, setup).missing)

    def judged(**only) -> tuple[bool, bool, bool]:
        v = evaluate(contract.model_copy(update={"constraints": [], "groups": [], **only}), setup)
        broken = bool(set(v.missing) - base or v.forbidden)
        return bool(v.sentences) or broken, broken, bool(v.holds_at_run_time or v.per_sample)

    out = []
    for row in contract.constraints:
        applies, broken, at_run = judged(constraints=[row])
        out.append(InputRule(kind="requires" if row.requires else "forbids",
                            when=[k.partition(".")[2] for k in row.when],
                            names=list(row.requires or row.forbids), says=_plain(sentence(row)),
                            applies=applies, broken=broken, at_run=at_run))
    for group in contract.groups:
        applies, broken, at_run = judged(groups=[group])
        out.append(InputRule(kind=group.kind.value, when=[k.partition(".")[2] for k in group.when],
                            names=list(group.members), says=_plain(group_sentence(group)),
                            applies=applies or not group.when, broken=broken, at_run=at_run))
    return out


def step_views(pipeline, layers, *, ids=None, fed=None, entered=None) -> list[StepView]:
    """Declared ports and recorded values, shared by resolved and authored canvases."""
    by_id = {step.id: step for step in pipeline.steps}
    fed = fed if fed is not None else {(s.id, i.port) for s in pipeline.steps
                                       for i in s.inputs if i.source}
    entered = entered if entered is not None else {c.type_id for c in pipeline.channels}
    gathered = {(s.id, i.port) for s in pipeline.steps for i in s.inputs if i.gather}
    runs = _runs(pipeline)
    asked = {q.key for q in open_questions(pipeline)}

    def ports_of(node_id: str) -> list[PortView]:
        step = by_id.get(node_id)
        if step is None:
            return []
        contract = _contract(layers, step.module.contract_id)
        if contract is None:
            # A tool this registry no longer has, in the file of an earlier run: the ports it was
            # wired by are what is known of it.
            return [PortView(name=i.port, type_id="", side="in", met=True) for i in step.inputs]
        states = {r.port: r for r in step.input_states}
        connected = {port.name: _connected_type(pipeline, layers, step, port)
                     for port in contract.consumes}
        return [
            PortView(
                name=port.name,
                type_id=connected[port.name],
                accepts=[a.type_id for a in port.accepts or []],
                side="in",
                gathers=(node_id, port.name) in gathered,
                optional=not port.required,
                state=states[port.name].state.value if port.name in states else None,
                reason=states[port.name].reason if port.name in states else None,
                adds=[o.name for o in contract.produces
                      if f"given.{port.name}" in (o.produced_when or {})],
                met=((node_id, port.name) in fed
                     or connected[port.name] in entered),
                # The conventional alternative — index 0 is the contract author's own first
                # choice, the same ordering `compatibility.requires` carries.
                states=sorted(port.alternatives()[0].states) if port.alternatives() else [],
            )
            for port in contract.consumes
        ] + [
            PortView(name=port.name, type_id=port.type_id, side="out", met=True,
                     states=sorted(port.state), only=_only_with(port.produced_when))
            for port in contract.produces
        ]

    return [
        StepView(id=step.id, process=step.process, contract_id=step.module.contract_id,
                 does=_does(layers, step.module.contract_id),
                 measures=_measures(layers, step.module.contract_id),
                 tier=int(step.why.tier), runs=runs[step.id], reason=step.why.reason,
                 open=step.id in asked,
                 ports=ports_with_rules(ports_of(step.id), rules_of(
                     step, _contract(layers, step.module.contract_id))),
                 checked_per_sample=[rule.says for rule in step.sample_rules],
                 takes_samples=guard_view(step.guard),
                 parts=parts_view(step.parts),
                 rules=rules_of(step, _contract(layers, step.module.contract_id)),
            settings=[
                SettingView(
                    name=setting.name,
                    value=None if setting.value is None else str(setting.value),
                    via=str(setting.via),
                    tier=int(setting.why.tier),
                    reason=setting.why.reason,
                    open=f"{step.id}.{setting.name}" in asked,
                    axis_reason=setting.why.axis_reason,
                    domain=_domain(layers, step.module.contract_id, setting.name),
                    because=_because(layers, step.module.contract_id, setting.name),
                    explain=_explain(layers, step.module.contract_id, setting.name),
                    premise=[record.prose() for record in setting.why.premise],
                    optional=setting.via in OMITTABLE,
                    evidence=evidence_of(setting.why.premise),
                    standing=standing_of(tier=int(setting.why.tier),
                                         optional=setting.via in OMITTABLE,
                                         evidence=evidence_of(setting.why.premise),
                                         open=f"{step.id}.{setting.name}" in asked),
                    at_run=at_run_view(setting.at_run),
                )
                for setting in (step.settings)
            ],
        )
        for node_id in (ids if ids is not None else list(by_id))
        for step in [by_id[node_id]]
    ]


def _does(layers, contract_id: str) -> str | None:
    """The first of a contract's roles that has a label, in the stack's words."""
    contract = _contract(layers, contract_id)
    labels = layers.roles.labels
    return next((labels[r] for r in (contract.roles if contract else []) if r in labels), None)


def _measures(layers, contract_id: str) -> bool:
    contract = _contract(layers, contract_id)
    return contract is not None and "measurement" in contract.roles


def _view(ir, pipeline, layers) -> BuiltPipeline:
    """The IR, laid out, as the canvas reads it.

    **Takes the three parts rather than an `orchestrate.Built`** so a *drawn* graph can render
    through the same view: `materialise.ir_of` produces a `PipelineIR` and `layout.of` takes one,
    so a hand-drawn pipeline reaches the existing canvas with no component change at all. That is
    spec §2's "the same knowledge from a different route" arriving where it is cheapest.

    Layout stays in Python for the reason `CLAUDE.md` gives — the canvas is as deterministic as
    the emitted `.nf` — so a drawn graph must not be laid out in the browser either.
    """
    # **The declared ports, not the wired ones.** The canvas spreads its chevrons over every
    # port a contract declares; layout spread its anchors over the ports that happened to have
    # wires, so for `featurecounts` — two declared inputs, one wired — the chevron sat at x=77
    # and the wire ended at x=116. Thirty-nine pixels onto nothing, and only ever right when a
    # node was fully wired. Found by the operator dragging.
    declared: dict[str, tuple[list[str], list[str]]] = {}
    for step in pipeline.steps:
        contract = _contract(layers, step.module.contract_id)
        declared[step.id] = (
            [port.name for port in contract.consumes],
            [port.name for port in contract.produces],
        )
    placed = layout.of(ir, ports=declared)
    steps = step_views(pipeline, layers, ids=[node.id for node in placed.nodes],
                       fed={(e.to_node, e.to_port) for e in ir.edges})

    # **Every decision, step and setting.** The bar counted steps only and reported *0 needing
    # your decision* on a pipeline whose `seq_platform` exits at tier 4 — understating on the one
    # element that carries the product's claim, which is the failure
    # `test_a_tier_three_choice_is_not_counted_as_settled` guards from the other side.
    #
    # `dashboard.html` counts parameters (`n.params.forEach(p => c[p.t]++)`) and not the module
    # choice. Both are counted here, because both carry a tier and both can be tier 4 —
    # `CLAUDE.md`: *module choices carry a tier too, and `needs_review()` lists a tier-4 one by
    # node rather than only as a record a reviewer would have to join by hand.*
    provenance: dict[str, int] = {}
    for step in steps:
        provenance[str(step.tier)] = provenance.get(str(step.tier), 0) + 1
        for setting in step.settings:
            provenance[str(setting.tier)] = provenance.get(str(setting.tier), 0) + 1
    decisions = sum(provenance.values())
    settled = sum(n for tier, n in provenance.items() if tier in {"1", "2"})

    # **Read off the artifact, which is the point.** A port names a channel by name now, so
    # the mapping the canvas needs is already recorded rather than recomputable — and the
    # states come from the consuming port, which is the same place `ports_of` reads them.
    port_states = {
        f"{step.id}.{port.name}": port.states
        for step in steps
        for port in step.ports
        if port.side == "in"
    }
    feeds: dict[str, list[str]] = {channel.name: [] for channel in pipeline.channels}
    for step in pipeline.steps:
        for item in step.inputs:
            if item.channel is not None and item.channel in feeds:
                feeds[item.channel].append(f"{step.id}.{item.port}")
    channels = [
        ChannelView(
            name=channel.name,
            grain=channel.grain.value,
            count=counted(pipeline) if channel.grain.value == "sample" else None,
            param=channel.param,
            type_id=channel.type_id,
            states=port_states.get(feeds[channel.name][0], []) if feeds[channel.name] else [],
            ports=feeds[channel.name],
        )
        for channel in pipeline.channels
    ]

    return BuiltPipeline(
        steps=steps,
        channels=channels,
        layout=Placement(
            nodes=[PlacedNode(**vars(n)) for n in placed.nodes],
            wires=[
                PlacedWire(
                    from_node=w.from_node,
                    from_port=w.from_port,
                    to_node=w.to_node,
                    to_port=w.to_port,
                    type_id=w.type_id,
                    points=[Point(x=p.x, y=p.y) for p in w.points],
                    label_at=Point(x=w.label_at.x, y=w.label_at.y),
                )
                for w in placed.wires
            ],
            width=placed.width,
            height=placed.height,
        ),
        provenance=provenance,
        settled_share=(settled / decisions) if decisions else 0.0,
        needs_review=[
            step.id
            for step in steps
            if step.tier == 4 or any(setting.tier == 4 for setting in step.settings)
        ],
    )


@lru_cache(maxsize=8)
def _built(goal_json: str, registry_digest: str) -> BuiltPipeline:
    """Both halves of the key matter: a changed goal is a different pipeline, and a changed
    registry can resolve the same goal differently. Leaving the digest out is how a cache
    outlives the thing it was computed from."""
    roots = list(registry_roots())
    built = orchestrate.build(
        Goal.model_validate_json(goal_json),
        registry_roots=roots,
        prepared=registry.prepared(roots),
    )
    return _view(built.ir, built.pipeline, built.layers)


def of(goal: Goal) -> BuiltPipeline:
    return _built(goal.model_dump_json(), registry.digest())


def modules() -> list[ModuleView]:
    """Every landed contract, for the picker.

    Reads the same cached stack every other service does, so offering the whole registry costs
    nothing a build was not already paying.
    """
    stack = registry.stack()
    return sorted(
        (
            ModuleView(
                contract_id=contract.id,
                tool=contract.id.partition("@")[0].partition("/")[2] or contract.id,
                process=contract.nf_process,
                roles=list(contract.roles),
                needs=[port.type_id for port in contract.consumes],
                makes=[port.type_id for port in contract.produces],
                container=contract.container,
            )
            for contract in stack.registry.all()
        ),
        key=lambda module: (module.roles[0] if module.roles else "", module.tool),
    )


def example() -> BuiltPipeline:
    """The spine, from the goal committed in `examples/`."""
    return of(pipeline_file.goal_from(settings.example_goal))


def _runs(pipeline) -> dict[str, str]:
    """`per_item` or `once` for every step, propagated through the artifact to a fixed point.

    Iterated rather than walked in order, because nothing here promises `pipeline.steps` is
    topological and a wrong order would silently under-count — a step seen before its producer
    reads `once` and never learns otherwise. A handful of passes over a handful of steps.
    """
    sample = {channel.name for channel in pipeline.channels if channel.grain.value == "sample"}
    per_item: set[str] = set()
    moved = True
    while moved:
        moved = False
        for step in pipeline.steps:
            if step.id in per_item:
                continue
            for item in step.inputs:
                if item.gather:
                    continue
                upstream = item.source.split(".", 1)[0] if item.source else None
                if (item.channel in sample) or (upstream in per_item):
                    per_item.add(step.id)
                    moved = True
                    break
    return {step.id: ("per_item" if step.id in per_item else "once") for step in pipeline.steps}


def counted(pipeline) -> int | None:
    """`n_samples`, when the profile carries it as a whole number. **Never a guess.**"""
    for measured in pipeline.goal.profile.measurements:
        value = measured.value
        if measured.measurement == "n_samples" and isinstance(value, int) and not isinstance(
            value, bool
        ):
            return value
    return None
