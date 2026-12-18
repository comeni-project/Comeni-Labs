"""Tools and versions: each tool a step runs, the version and container it runs at."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import (
    Cell,
    Code,
    Definitions,
    Link,
    Numbering,
    Paragraph,
    SectionModel,
    Table,
    Text,
)
from comeni_report.sections.references import note_of
from comeni_report.wording import GLOSSARY


class Tools:
    key = "tools"
    heading = "Tools and versions"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        if not facts.steps:
            return None
        seen: set[str] = set()
        rows: list[list[Cell]] = []
        for step in facts.steps:
            if step.module in seen:
                continue
            seen.add(step.module)
            note = note_of(facts, step)
            home = note.homepage if note else None
            rows.append([
                Text(text=step.tool), Text(text=step.version),
                Code(text=step.container) if step.container else Text(text="not recorded"),
                Link(text=home, href=home) if home else Text(text=""),
            ])
        number = numbers.table()
        return SectionModel(key=self.key, heading=self.heading, blocks=[
            Paragraph(text=f"Table {number} lists each tool, the version it runs at and the "
                           "container it runs in."),
            Table(number=number, caption="Tools, versions and containers.",
                  head=["Tool", "Version", "Container", "Homepage"], rows=rows),
            Definitions(terms=[("Container", GLOSSARY["Container"])]),
        ])
