"""The report's sections, in reading order. Adding one is one class and one entry here."""

from comeni_report.facts import ReportFacts
from comeni_report.sections.base import Numbering, Section, SectionModel
from comeni_report.sections.changes import Changes
from comeni_report.sections.choices import Choices
from comeni_report.sections.closing import Closing
from comeni_report.sections.heads_up import HeadsUp
from comeni_report.sections.inputs import Inputs
from comeni_report.sections.methods import Methods
from comeni_report.sections.references import References
from comeni_report.sections.rerun import Rerun
from comeni_report.sections.run import Run
from comeni_report.sections.settings import Settings
from comeni_report.sections.steps import Steps
from comeni_report.sections.tools import Tools

SECTIONS: tuple[Section, ...] = (
    HeadsUp(), Inputs(), Steps(), Choices(), Changes(), Settings(), Tools(), Run(), Methods(),
    References(), Rerun(), Closing(),
)


def build_sections(facts: ReportFacts) -> list[SectionModel]:
    """Every section with something to say, numbered in one pass."""
    numbers = Numbering()
    return [model for section in SECTIONS if (model := section.build(facts, numbers)) is not None]
