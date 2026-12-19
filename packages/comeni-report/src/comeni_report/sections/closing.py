"""The fixed closing note: what the tools are, and what this pipeline is not."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Numbering, Paragraph, SectionModel
from comeni_report.wording import FOOTER


class Closing:
    key = "closing"
    heading = "A note on use"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        return SectionModel(key=self.key, heading=self.heading, blocks=[Paragraph(text=FOOTER)])
