"""What you gave us: the data, as its stated and measured facts. Never a sample's name."""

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


class Inputs:
    key = "inputs"
    heading = "What you gave us"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        if not facts.inputs_given and not facts.inputs:
            return None
        blocks = []
        if facts.inputs_given:
            blocks.append(Paragraph(text=f"Your data: {'; '.join(facts.inputs_given)}."))
        if facts.inputs:
            number = numbers.table()
            blocks.append(Paragraph(text=f"Table {number} lists what is known about it."))
            blocks.append(Table(
                number=number, caption="What is known about your data.",
                head=["What", "Value", "Known from"],
                rows=[[Text(text=f.label), Text(text=f.value), Text(text=f.how)]
                      for f in facts.inputs]))
        if any(f.label == "Paired-end reads" for f in facts.inputs):
            blocks.append(Definitions(terms=[("Paired-end", GLOSSARY["Paired-end"])]))
        return SectionModel(key=self.key, heading=self.heading, blocks=blocks)
