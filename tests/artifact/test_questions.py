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


def _built(tmp_path, starter_text: str, *registries: str):
    """Build a starter through `mendel build` and load what it wrote."""
    from mendel_compiler import pipeline_file
    from mendel_compiler.cli import main
    from support.paths import ROOT

    starter = tmp_path / "starter.yml"
    starter.write_text(starter_text)
    out = tmp_path / "out"
    extra = [arg for layer in registries for arg in ("--registry", layer)]
    assert main(["build", str(starter), "--out", str(out), "--root", str(ROOT), *extra]) == 0
    return pipeline_file.load(out / "pipeline.yml")


def test_the_curated_star_settings_stay_decided_at_run_time(tmp_path):
    """The three STAR setting rules derive their value from `genome_length`, unknown in the
    example: they are run-time lookups, not rules that cannot apply."""
    from support.paths import ROOT

    pipeline = _built(tmp_path, (ROOT / "examples" / "rnaseq.yml").read_text())
    by_name = {(s.id, t.name): t for s in pipeline.steps for t in s.settings}
    settings = [by_name[k] for k in by_name if k[1] in ("sa_index_nbases", "memory")]
    assert len(settings) == 3, sorted(by_name)
    for setting in settings:
        assert setting.at_run is not None
        assert setting.why.tier.value == 3
