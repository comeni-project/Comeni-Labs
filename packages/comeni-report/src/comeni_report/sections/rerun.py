"""How to run it again: what the pipeline was built with, and the saved file itself."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Download, Numbering, Paragraph, SectionModel


class Rerun:
    key = "rerun"
    heading = "How to run it again"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        built = f"This pipeline was built with Comeni {facts.comeni_version}"
        if facts.registry and facts.registry.release:
            built += f", from registry release {facts.registry.release}"
            if facts.registry.signature == "verified":
                built += ", whose signature was verified"
        blocks = [Paragraph(text=built + ". Every tool runs in the container listed under "
                                         "Tools and versions, at a fixed version.")]
        if facts.pipeline_text:
            blocks += [
                Paragraph(text="The saved pipeline is attached to this page. Open it in Comeni "
                               "to look at it, change it, or run it again."),
                Download(label="Download the saved pipeline (pipeline.yml)",
                         filename="pipeline.yml", mime="text/yaml", text=facts.pipeline_text),
            ]
        return SectionModel(key=self.key, heading=self.heading, blocks=blocks)
