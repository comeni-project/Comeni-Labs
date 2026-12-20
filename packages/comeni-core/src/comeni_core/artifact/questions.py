"""What a pipeline still needs a person for: **the one list** (audit 1, P3).

Five places each worked it out: the agent, the canvas, the run sheet, the list of analyses and the
report. They disagreed. The agent never asked about strandedness, because a fact nobody knew was a
question none of them looked for, and the report counted an optional setting as undecided where
the app did not.

A question is open when nothing settled it: no rule, nobody's answer and no fact. A setting left to
the tool's own default is not one, and neither is a fact each sample's row of the samplesheet
gives.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from comeni_core.artifact.pipeline import Pipeline, Why
from comeni_core.plan.decision import DecisionKind, FactDecision
from comeni_core.plan.tiers import Tier, ValueSource
from comeni_core.spell.routes import OMITTABLE


class QuestionKind(StrEnum):
    TOOL = "tool"
    """Which tool a step runs."""
    SETTING = "setting"
    FACT = "fact"
    """Something about the data that a step reads, such as strandedness."""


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


def open_questions(pipeline: Pipeline) -> list[OpenQuestion]:
    """Every question still open in `pipeline`, steps in order, then the facts."""
    found: list[OpenQuestion] = []
    tools = set()
    for step in pipeline.steps:
        if _open(step.why):
            tools.add(step.module.contract_id)
            found.append(OpenQuestion(key=step.id, kind=QuestionKind.TOOL, step=step.id,
                                      subject="tool", what=f"which tool {step.id} runs",
                                      why_open=step.why.reason))
        for setting in step.settings:
            if _open(setting.why) and setting.via not in OMITTABLE and setting.at_run is None:
                found.append(OpenQuestion(
                    key=f"{step.id}.{setting.name}", kind=QuestionKind.SETTING, step=step.id,
                    subject=setting.name, what=f"{setting.name} for {step.id}",
                    why_open=setting.why.reason))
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
