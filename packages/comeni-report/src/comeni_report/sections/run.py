"""How the run went: its outcome and span, each step's tasks, and where to look first."""

from wiener_core.state import RunPhase

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import (
    Definitions,
    Numbering,
    Paragraph,
    SectionModel,
    Table,
    Text,
)
from comeni_report.wording import GLOSSARY

_OUTCOME = {
    RunPhase.SUCCEEDED: "The run finished after {}.",
    RunPhase.FAILED: "The run failed after {}.",
    RunPhase.CANCELLED: "The run was stopped after {}.",
    RunPhase.LOST: "The run stopped reporting after {}.",
}
UNDESCRIBED = "not described by this pipeline"


def duration(started_ms: int | None, ended_ms: int | None) -> str:
    """`2 min 5 s`, `30 s`, `1 h 4 min`; `a time not recorded` without both ends."""
    if started_ms is None or ended_ms is None:
        return "a time not recorded"
    seconds = max(0, round((ended_ms - started_ms) / 1000))
    hours, rest = divmod(seconds, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes} min"
    return f"{minutes} min {seconds} s" if minutes else f"{seconds} s"


class Run:
    key = "run"
    heading = "How the run went"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        run = facts.run
        if run is None:
            return None
        outcome = _OUTCOME.get(run.phase)
        blocks: list = [Paragraph(text=outcome.format(duration(run.started_ms, run.ended_ms))
                                  if outcome else
                                  "The run has not finished; this report shows it as it stands.")]
        if not any(row.reached for row in run.rows):
            blocks.append(Paragraph(text="No step started."))
            return SectionModel(key=self.key, heading=self.heading, blocks=blocks)
        tools = {s.process: s.tool for s in facts.steps}
        number = numbers.table()
        blocks += [
            Paragraph(text=f"Table {number} shows each step's tasks: one per sample, or one for "
                           "the whole study."),
            Table(number=number, caption="Tasks per step.",
                  head=["Step", "Tasks", "Done", "Failed", "Reused"],
                  rows=[[Text(text=tools.get(row.process, row.process) if row.declared
                              else f"{row.process} ({UNDESCRIBED})"),
                         Text(text=str(row.tasks)), Text(text=str(row.done)),
                         Text(text=str(row.failed)), Text(text=str(row.cached))]
                        for row in run.rows]),
        ]
        last = list(dict.fromkeys(s.tool for s in facts.steps if s.id in facts.terminal))
        if last and run.phase == RunPhase.SUCCEEDED:
            blocks.append(Paragraph(text=f"Open first: the results of {', '.join(last)}, the "
                                         "last steps, which nothing else reads."))
        if any(row.cached for row in run.rows):
            blocks.append(Definitions(terms=[("Reused", GLOSSARY["Reused"])]))
        return SectionModel(key=self.key, heading=self.heading, blocks=blocks)
