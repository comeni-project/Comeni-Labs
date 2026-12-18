"""Our choices: every recorded decision, grouped by who made it, what needs a look first."""

from comeni_report.facts import DecisionFact, ReportFacts
from comeni_report.sections.base import (
    Cell,
    Numbering,
    Paragraph,
    SectionModel,
    Subheading,
    Table,
    Text,
)
from comeni_report.wording import GROUP_WHAT, GROUPS, YOU


def _tool(facts: ReportFacts, step: str) -> str:
    return next((s.tool for s in facts.steps if s.id == step), step)


def what_words(d: DecisionFact) -> str:
    return {"tool": "which tool", "presence": "why this step is there"}.get(d.kind, d.what)


def _why(d: DecisionFact) -> str:
    parts = [d.reason.rstrip(".") + "." if d.reason else ""]
    if d.overrode:
        parts.append(d.overrode)
    if d.facts:
        parts.append(f"It read: {'; '.join(d.facts)}.")
    if d.checked:
        parts.append("Checked by you.")
    return " ".join(p for p in parts if p)


def choice_rows(facts: ReportFacts, decisions: list[DecisionFact]) -> list[list[Cell]]:
    """Step, what was decided, the value, and why: one row each."""
    return [[Text(text=_tool(facts, d.step)), Text(text=what_words(d)), Text(text=d.value),
             Text(text=_why(d))] for d in decisions]


class Choices:
    key = "choices"
    heading = "Our choices"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        if not facts.decisions:
            return None
        intro = ("Every choice behind this pipeline is listed below, grouped by who made it. "
                 "Choices the AI made, and choices nobody has made yet, come first.")
        if any(d.group == YOU for d in facts.decisions):
            intro += " Choices a person made are listed under What you changed."
        blocks: list = [Paragraph(text=intro)]
        for group in (g for g in GROUPS if g != YOU):
            mine = [d for d in facts.decisions if d.group == group]
            if not mine:
                continue
            number = numbers.table()
            blocks += [
                Subheading(text=group),
                Paragraph(text=f"{GROUP_WHAT[group].capitalize()}. Table {number}."),
                Table(number=number, caption=f"{group}.",
                      head=["Step", "Choice", "Value", "Why"], rows=choice_rows(facts, mine)),
            ]
        return SectionModel(key=self.key, heading=self.heading, blocks=blocks)
