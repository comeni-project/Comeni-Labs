"""Everything the report states, worked out once from the saved pipeline (and a run, if any).

Sections only arrange these facts into sentences and tables; renderers only lay those out. Every
word a reader sees for an internal idea comes from `wording`, so nothing past this layer needs to
know what a tier or a value source is. Collections are in pipeline order or sorted, so the same
inputs give the same facts.
"""

from datetime import date

from comeni_core.artifact import outputs
from comeni_core.artifact.about import RegistryNote, ToolNote, tool_of
from comeni_core.artifact.pipeline import AiChoice, Pipeline, Why
from comeni_core.artifact.questions import open_questions
from comeni_core.artifact.wiring import last_steps
from comeni_core.goal.premise import PremiseOrigin
from comeni_core.plan.at_run import AtRun
from comeni_core.plan.decision import DecisionKind
from comeni_core.plan.tiers import Coverage, Tier, ValueSource
from dag_core.layout import of as layout_of
from pydantic import BaseModel, ConfigDict, Field
from wiener_core.graph import graph_of
from wiener_core.overview import ProcessRow

from comeni_report import wording as w

_FROZEN = ConfigDict(extra="forbid", frozen=True)
WHOLE = "Whole pipeline"
"""Where a decision that belongs to no one step is listed."""
MEASURER_PREFIX = outputs.MEASURE_PREFIX
"""Comeni's own measuring steps: they read a fact for a setting decided in the run (#625)."""


class RunFacts(BaseModel):
    """What a run did, as the report needs it: its outcome, its span and one row per step."""

    model_config = _FROZEN

    phase: str
    started_ms: int | None = None
    ended_ms: int | None = None
    rows: list[ProcessRow] = Field(default_factory=list)


class ReportInputs(BaseModel):
    """Everything the report is made from. Nothing else is read: no clock, no registry."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    pipeline: Pipeline
    name: str
    """The analysis's name, a label kept outside the pipeline so renaming changes nothing."""
    comeni_version: str
    made_on: date | None = None
    """None leaves the date out, for a report that must be the same whenever it is made."""
    pipeline_text: str | None = None
    """The saved `pipeline.yml` as written, embedded in the report so it is enough to rebuild."""
    run: RunFacts | None = None


class DecisionFact(BaseModel):
    """One decided thing, in a reader's words."""

    model_config = _FROZEN

    step: str
    kind: str
    """`tool`, `presence` (why the step is there), `setting`, or `decision` (an ambiguity)."""
    what: str
    value: str
    who: str
    group: str
    reason: str
    method: str = ""
    facts: list[str] = Field(default_factory=list)
    overrode: str | None = None
    """For a value the AI set over a rule's: the rule and the value it gave."""
    checked: bool = False
    """An AI choice a person has reviewed as it stands."""
    premise_note: str | None = None
    """Why the fact behind this choice deserves a look, when it does."""


class StepFact(BaseModel):
    model_config = _FROZEN

    id: str
    process: str
    """The Nextflow process it runs as: how a run's overview names it."""
    tool: str
    description: str | None = None
    """The registry's words for the tool; None when the pipeline does not record them."""
    module: str
    version: str
    container: str | None = None
    """The image without its digest: the digest stays in the embedded pipeline file."""


class Box(BaseModel):
    model_config = _FROZEN

    label: str
    x: int
    y: int
    width: int
    height: int


class Diagram(BaseModel):
    """The steps as `dag-core` lays them out, in whole numbers, labelled by tool."""

    model_config = _FROZEN

    width: int
    height: int
    boxes: list[Box]
    lines: list[list[tuple[int, int]]]


class InputFact(BaseModel):
    model_config = _FROZEN

    label: str
    value: str
    how: str
    """Who or what established it, in a reader's words."""


class ReportFacts(BaseModel):
    model_config = _FROZEN

    name: str
    comeni_version: str
    made_on: date | None
    goal: list[str]
    inputs_given: list[str]
    inputs: list[InputFact]
    steps: list[StepFact]
    decisions: list[DecisionFact]
    tools: list[ToolNote]
    registry: RegistryNote | None
    has_about: bool
    unverified: list[str]
    """Tools whose source could not be checked against what the registry declares."""
    terminal: list[str]
    """Steps nothing else reads from: where the results are."""
    questions: list[str] = []
    """What the pipeline still needs a person for (`open_questions`), in words."""
    diagram: Diagram
    pipeline_text: str | None
    run: RunFacts | None


def _premise_note(why: Why) -> str | None:
    """How weak the fact behind a choice is, as `rests on a fact that was <this>`."""
    for premise in why.premise:
        label = w.fact_label(premise.id).lower()
        if premise.origin is PremiseOrigin.MODEL_READ:
            return f"read by the AI from a sample of the data ({label})"
        if premise.origin is PremiseOrigin.UNMEASURED:
            return f"not measured ({label})"
        if premise.coverage is Coverage.HEAD:
            return f"measured from part of the data only ({label})"
    return None


def _overrode(why: Why) -> str | None:
    if why.overrode is None:
        return None
    o = why.overrode
    text = f"Over the rule “{o.rule}”, which gave {w.plain_value(o.value)}"
    return text + (f" ({o.cite})." if o.cite else ".")


def _checked(step: str, what: str, choices: list[AiChoice]) -> bool:
    # The agent records a tool or a step it added as `chose …`, a setting as `set … to …`.
    words = "chose" if what in ("tool", "why this step") else f"set {what} to"
    mine = [c for c in choices if c.node == step and c.what.startswith(words)]
    return bool(mine) and all(c.reviewed for c in mine)


def _decision(step: str, kind: str, what: str, why: Why, value, choices: list[AiChoice],
              at_run: AtRun | None = None) -> DecisionFact:
    shown = value if value is not None else why.for_value
    who = w.NOBODY if why.tier is Tier.AMBIGUOUS and why.source is ValueSource.RESOLVER \
        else w.SOURCE_WORDS[why.source]
    group = w.group_of(why.tier, why.source)
    facts = [f"{w.fact_label(p.id)} = {w.plain_value(p.value)}" for p in why.premise]
    if at_run is not None:
        group, who = w.IN_THE_RUN, "a rule, while the pipeline runs"
        facts = [f"{w.fact_label(f.measurement)}, measured in the run" for f in at_run.facts]
        shown = "set in the run" if shown is None else shown
    return DecisionFact(
        step=step, kind=kind, what=what, value=w.plain_value(shown), who=who, group=group,
        reason=why.reason, method=why.axis_reason, facts=facts, overrode=_overrode(why),
        checked=why.source is ValueSource.MODEL and _checked(step, what, choices),
        premise_note=_premise_note(why),
    )


def _decisions(pipeline: Pipeline) -> list[DecisionFact]:
    choices = list(pipeline.ai_choices)
    out: list[DecisionFact] = []
    for step in pipeline.steps:
        out.append(_decision(step.id, "tool", "tool", step.why, step.module.contract_id, choices))
        if step.presence is not None:
            out.append(_decision(step.id, "presence", "why this step", step.presence, None,
                                 choices))
        out += [_decision(step.id, "setting", s.name, s.why, s.value, choices, s.at_run)
                for s in step.settings]
    shown = {f"{d.step}.{d.what}" for d in out}
    steps = {step.id for step in pipeline.steps}
    contracts = {step.module.contract_id for step in pipeline.steps}
    for record in sorted(pipeline.decisions, key=lambda d: (str(d.subject), str(d.key))):
        if str(record.key) in shown:
            continue
        human = getattr(record, "human_override", None)
        model = getattr(record, "model_override", None)
        source = ValueSource.HUMAN if human is not None else (
            ValueSource.MODEL if model is not None else ValueSource.RESOLVER)
        answer = human if human is not None else model if model is not None else \
            getattr(record, "chosen", None)
        # Which tool produces a type (`producer:alignment.bam`) is a step's tool choice when
        # that tool is a step here, and is listed there already.
        if record.kind == DecisionKind.PRODUCER and answer in contracts:
            continue
        # A setting's record is keyed `<step>.<setting>`; anything else is the whole pipeline's.
        first, _, rest = str(record.key).partition(".")
        step = first if rest and first in steps else WHOLE
        who = w.NOBODY if record.tier is Tier.AMBIGUOUS and source is ValueSource.RESOLVER \
            else w.SOURCE_WORDS[source]
        out.append(DecisionFact(
            step=step, kind="decision", what=str(record.subject),
            value=w.plain_value(answer), who=who,
            group=w.group_of(record.tier, source),
            reason=getattr(record, "override_reason", "") or record.reason))
    return out


def _told_apart(steps: list[StepFact]) -> list[StepFact]:
    """Two steps of one tool (STAR builds an index, then aligns) named by what each runs:
    `STAR (genomegenerate)`, `STAR (align)`."""
    counts: dict[str, int] = {}
    for step in steps:
        counts[step.tool] = counts.get(step.tool, 0) + 1
    out = []
    for step in steps:
        parts = step.module.split("@", 1)[0].split("/")
        if counts[step.tool] > 1 and len(parts) > 2:
            step = step.model_copy(update={"tool": f"{step.tool} ({parts[2]})"})
        out.append(step)
    return out


def _named(decisions: list[DecisionFact], steps: list[StepFact]) -> list[DecisionFact]:
    """A tool choice's value as the tool's name and version, not the registry's identifier."""
    label = {s.id: f"{s.tool} {s.version}" for s in steps}
    by_module = {s.module: f"{s.tool} {s.version}" for s in steps}
    out = []
    for d in decisions:
        if d.kind == "tool" and d.step in label:
            d = d.model_copy(update={"value": label[d.step]})
        elif d.value in by_module:
            d = d.model_copy(update={"value": by_module[d.value]})
        out.append(d)
    return out


def _terminal(pipeline: Pipeline) -> list[str]:
    last = set(last_steps(pipeline))
    # A measuring step hands a fact to a setting at run time, not a result to anybody.
    return [s.id for s in pipeline.steps if s.id in last
            and not s.module.contract_id.startswith(MEASURER_PREFIX)]


def _diagram(pipeline: Pipeline, steps: list[StepFact]) -> Diagram:
    names = {s.id: s.tool for s in steps}
    placed = layout_of(graph_of(pipeline))
    return Diagram(
        width=placed.width, height=placed.height,
        boxes=[Box(label=names.get(n.id, n.id), x=n.x, y=n.y, width=n.width, height=n.height)
               for n in placed.nodes],
        lines=[[(p.x, p.y) for p in wire.points] for wire in placed.wires],
    )


def facts_of(inputs: ReportInputs) -> ReportFacts:
    pipeline = inputs.pipeline
    about = pipeline.about
    notes = {t.id: t for t in about.tools} if about else {}
    steps = []
    for step in pipeline.steps:
        note = notes.get(tool_of(step.module.contract_id))
        contract = step.module.contract_id
        steps.append(StepFact(
            id=step.id, process=step.process, tool=note.name if note else tool_of(contract),
            description=note.description if note else None, module=contract,
            version=contract.rsplit("@", 1)[1] if "@" in contract else "not recorded",
            container=step.module.container.split("@sha256:", 1)[0]
            if step.module.container else None))
    unverified = sorted({notes[k].name if (k := tool_of(c)) in notes else k
                         for c in pipeline.registry.unverified})
    steps = _told_apart(steps)
    goal = list(about.goal) if about else [str(t) for t in pipeline.intent.want]
    untitled = goal[0].split(":", 1)[0].capitalize() if goal else "A pipeline"
    return ReportFacts(
        name=inputs.name or untitled, comeni_version=inputs.comeni_version, made_on=inputs.made_on,
        goal=goal,
        inputs_given=list(about.inputs) if about else [i.type_id for i in pipeline.facts.inputs],
        inputs=[InputFact(label=w.fact_label(m.measurement), value=w.plain_value(m.value),
                          how=w.SOURCE_WORDS[m.source])
                for m in sorted(pipeline.facts.measurements, key=lambda m: m.measurement)],
        steps=steps, decisions=_named(_decisions(pipeline), steps),
        tools=list(about.tools) if about else [], registry=about.registry if about else None,
        has_about=about is not None, unverified=unverified, terminal=_terminal(pipeline),
        questions=[q.what for q in open_questions(pipeline)],
        diagram=_diagram(pipeline, steps),
        pipeline_text=inputs.pipeline_text, run=inputs.run,
    )
