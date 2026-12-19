"""Settings in plain words: only those a decision set; the standard ones are counted."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Numbering, Paragraph, SectionModel, Table, Text, plural
from comeni_report.sections.choices import _tool
from comeni_report.wording import FORCED, STANDARD


class Settings:
    key = "settings"
    heading = "Settings"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        settings = [d for d in facts.decisions if d.kind == "setting"]
        if not settings:
            return None
        decided = [d for d in settings if d.group not in (STANDARD, FORCED)]
        rest = len(settings) - len(decided)
        blocks = []
        if decided:
            number = numbers.table()
            blocks += [
                Paragraph(text=f"Table {number} lists the settings a decision set for this data."),
                Table(number=number, caption="Settings set for this data.",
                      head=["Step", "Setting", "Value"],
                      rows=[[Text(text=_tool(facts, d.step)), Text(text=d.what),
                             Text(text=d.value)] for d in decided]),
            ]
        if rest:
            blocks.append(Paragraph(text=(
                f"{plural(rest, 'other setting keeps its', 'other settings keep their')} "
                "standard value, or the one your inputs force.")))
        return SectionModel(key=self.key, heading=self.heading, blocks=blocks)
