"""How the run went: filled in by the run report (Task 7); nothing to say before a run."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Numbering, SectionModel


class Run:
    key = "run"
    heading = "How the run went"

    def build(self, facts: ReportFacts, numbers: Numbering) -> SectionModel | None:
        if facts.run is None:
            return None
        return None
