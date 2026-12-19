"""A methods paragraph, ready to paste, numbered like the references."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Numbering, Paragraph, SectionModel
from comeni_report.sections.references import citations, note_of


class Methods:
    key = "methods"
    heading = "Methods"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        if not facts.steps:
            return None
        number = {key: i for i, (key, _) in enumerate(citations(facts), start=1)}
        built = f"This pipeline was built with Comeni {facts.comeni_version} [{number['Comeni']}]"
        if "registry" in number:
            built += f" from registry release {facts.registry.release} [{number['registry']}]"
        tools: list[str] = []
        for step in facts.steps:
            note = note_of(facts, step)
            name = note.name if note else step.tool
            cited = f"{name} [{number[name]}]" if name in number else name
            if cited not in tools:
                tools.append(cited)
        text = (f"{built}. In order, it runs: {', '.join(tools)}. Every choice, who made it and "
                "why, is listed in this report.")
        return SectionModel(key=self.key, heading=self.heading, blocks=[
            Paragraph(text=text, copyable=True)])
