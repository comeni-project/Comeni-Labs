"""What a pipeline still needs a person for: **the one list** (audit 1, P3).

Five places each worked it out: the agent, the canvas, the run sheet, the list of analyses and the
report. They disagreed. The agent never asked about strandedness, because a fact nobody knew was a
question none of them looked for, and the report counted an optional setting as undecided where
the app did not.

A question is open when nothing settled it: no rule, nobody's answer and no fact. A setting left to
the tool's own default is not one, and neither is a fact each sample's row of the samplesheet
gives. A setting a rule decides is one on any route when the rule's rows tie, or when none can
apply because a fact is unknown: the tool's default is then not what anything declared.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from comeni_core.artifact.pipeline import Pipeline, Why
from comeni_core.plan.decision import DecisionKind, FactDecision, ParamDecision, SourceDecision
from comeni_core.plan.tiers import Tier, ValueSource
from comeni_core.spell.routes import OMITTABLE


class QuestionKind(StrEnum):
    TOOL = "tool"
    """Which tool a step runs."""
    SETTING = "setting"
    FACT = "fact"
    """Something about the data that a step reads, such as strandedness."""
    WIRING = "wiring"
    """Which of two equally good upstream outputs feeds a step's input."""


class OpenQuestion(BaseModel):
    """One thing only a person can settle, and where it is asked."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    key: str
    """`star_align.seq_platform`, `star_align` for its tool, `fact.strandedness` for a fact."""
    kind: QuestionKind
    step: str | None = None
    """The step it is about; `None` for a fact, which is the analysis's."""
    subject: str
    what: str
    """What is asked, in a few words: `strandedness`, `seq_platform for star_align`."""
    why_open: str = ""
    """Why nothing settled it."""
    choices: list[str] = []
    """The answers it can have, where they are known."""


def _open(why: Why) -> bool:
    return why.tier is Tier.AMBIGUOUS and why.source is ValueSource.RESOLVER


def _why_rule(decision: ParamDecision) -> str:
    if decision.unknown:
        return (f"a rule decides it, but none of its rows can apply: "
                f"{', '.join(decision.unknown)} not known")
    return "the rule's rows tie: two of them match with different values"


def open_questions(pipeline: Pipeline) -> list[OpenQuestion]:
    """Every question still open in `pipeline`, steps in order, then the facts."""
    found: list[OpenQuestion] = []
    tools = set()
    decided = {decision.key: decision for decision in pipeline.decisions}
    for step in pipeline.steps:
        if _open(step.why):
            tools.add(step.module.contract_id)
            found.append(OpenQuestion(key=step.id, kind=QuestionKind.TOOL, step=step.id,
                                      subject="tool", what=f"which tool {step.id} runs",
                                      why_open=step.why.reason))
        for setting in step.settings:
            key = f"{step.id}.{setting.name}"
            rule = decided.get(key)
            rule = rule if isinstance(rule, ParamDecision) and (rule.tied or rule.unknown) else None
            if not _open(setting.why) or setting.at_run is not None:
                continue
            if setting.via in OMITTABLE and rule is None:
                continue
            found.append(OpenQuestion(
                key=key, kind=QuestionKind.SETTING, step=step.id,
                subject=setting.name, what=f"{setting.name} for {step.id}",
                why_open=_why_rule(rule) if rule is not None else setting.why.reason,
                choices=[str(v) for v in rule.candidates if v is not None] if rule else []))
    for decision in pipeline.decisions:
        if (isinstance(decision, SourceDecision) and decision.tier is Tier.AMBIGUOUS
                and decision.source is ValueSource.RESOLVER):
            step_id, _, subject = decision.key.partition(".")
            found.append(OpenQuestion(
                key=decision.key, kind=QuestionKind.WIRING, step=step_id, subject=subject,
                what=f"which output feeds {subject.removeprefix('source:')} of {step_id}",
                why_open=decision.reason, choices=[str(c) for c in decision.candidates]))
    stated = {fact.measurement for fact in pipeline.sheet_facts}
    asked: set[str] = set()
    for decision in pipeline.decisions:
        if decision.tier is not Tier.AMBIGUOUS or decision.kind is not DecisionKind.FACT:
            continue
        assert isinstance(decision, FactDecision)
        for measurement in decision.unknown:
            if measurement in stated or measurement in asked:
                continue
            asked.add(measurement)
            found.append(OpenQuestion(
                key=f"fact.{measurement}", kind=QuestionKind.FACT, subject=measurement,
                what=measurement.replace("_", " "), why_open=decision.reason,
                choices=[str(v) for v in decision.candidates]))
    return found
