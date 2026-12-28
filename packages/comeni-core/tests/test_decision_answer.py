"""Who answered a decision, and with what, has one owner: the decision (audit 5)."""

from comeni_core.plan.decision import FactDecision, ParamDecision
from comeni_core.review.answer import ValueSource


def _param(**over) -> ParamDecision:
    return ParamDecision(key="star.memory", subject="memory", reason="r", resolved_by="flag-only",
                         chosen="8 GB", **over)


def test_a_resolver_answer():
    record = _param()
    assert (record.answer, record.source, record.by_person) == ("8 GB", ValueSource.RESOLVER, False)


def test_a_persons_answer_wins():
    record = _param(human_override="16 GB")
    assert (record.answer, record.source, record.by_person) == ("16 GB", ValueSource.HUMAN, True)
    assert record.person_answer == "16 GB"


def test_a_models_answer_is_the_models_even_where_chosen_differs():
    record = _param(model_override="12 GB", model_override_by="builder-agent")
    assert (record.answer, record.source, record.by_person) == ("12 GB", ValueSource.MODEL, False)


def test_a_fact_decision_has_no_override_and_answers_nothing():
    record = FactDecision(key="star.strandedness", subject="strandedness", reason="r",
                          resolved_by="flag-only", unknown=["strandedness"])
    assert (record.answer, record.source, record.by_person) == (None, ValueSource.RESOLVER, False)
    assert record.person_answer is None
