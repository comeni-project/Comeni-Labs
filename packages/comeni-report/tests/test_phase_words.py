"""The report words every ended phase, and no other (audit 4, X7)."""

from comeni_report.sections.heads_up import STOPPED
from comeni_report.sections.run import _OUTCOME
from wiener_core.state import ENDED, RunPhase


def test_the_report_words_every_ended_phase():
    assert set(_OUTCOME) == ENDED
    assert set(STOPPED) == ENDED - {RunPhase.SUCCEEDED}
