"""One list of what a pipeline still needs a person for."""

import pytest
from comeni_core.artifact.questions import QuestionKind, open_questions
from mendel_api.services import blueprint
from support.goals import GOALS


def _asked(goal: str) -> dict[str, QuestionKind]:
    return {q.key: q.kind for q in open_questions(blueprint.resolve(GOALS[goal])[0].pipeline)}


def test_a_fact_nobody_knows_is_a_question():
    """P3: strandedness was in the file as undecided, and nothing asked it."""
    assert _asked("strandedness unknown") == {"fact.strandedness": QuestionKind.FACT}


def test_a_fact_each_samples_row_gives_is_not():
    assert _asked("strandedness varies") == {}


def test_a_tool_nobody_chose_is_asked_at_its_step():
    assert _asked("read length unknown") == {"star_align": QuestionKind.TOOL}


@pytest.mark.parametrize("goal", ["everything known", "a person's value"])
def test_a_setting_left_to_the_tools_default_is_not(goal):
    assert _asked(goal) == {}
