"""A run phase knows whether it has ended, its words and its tone (audit 4, X7): the ended set
was written out in nine places and the words in four, so "launching" reached the screen."""

from wiener_core.state import ENDED, RunPhase, Tone


def test_every_phase_has_words_and_a_tone():
    assert list(RunPhase)
    for phase in RunPhase:
        assert phase.words and phase.words[0].isupper()
        assert isinstance(phase.tone, Tone)


def test_the_ended_phases():
    assert {RunPhase.SUCCEEDED, RunPhase.FAILED, RunPhase.CANCELLED, RunPhase.LOST} == ENDED
    assert RunPhase.LAUNCHING.words == "Starting"
