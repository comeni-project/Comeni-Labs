"""What you changed: the choices a person made, on their own so a reader sees who was in charge."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Numbering, Paragraph, SectionModel, Table
from comeni_report.sections.choices import choice_rows
from comeni_report.wording import YOU


class Changes:
    key = "changes"
    heading = "What you changed"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        mine = [d for d in facts.decisions if d.group == YOU]
        if not mine:
            return None
        number = numbers.table()
        return SectionModel(key=self.key, heading=self.heading, blocks=[
            Paragraph(text=f"Table {number} lists what you, or another person, set yourselves."),
            Table(number=number, caption="Choices made by a person.",
                  head=["Step", "Choice", "Value", "Why"], rows=choice_rows(facts, mine)),
        ])
