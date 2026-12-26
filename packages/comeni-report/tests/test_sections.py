"""The report's sections: what each says, and that empty ones vanish without breaking numbering."""

from datetime import date

from comeni_core.artifact.pipeline import AiChoice, AiPoint, AiProvenance
from comeni_core.plan.tiers import ValueSource
from comeni_report.facts import ReportInputs, facts_of
from comeni_report.sections import build_sections
from comeni_report.sections.base import Figure, Items, Paragraph, Table


def _sections(pipeline, **extra):
    inputs = ReportInputs(pipeline=pipeline, name="RNA-seq counts", comeni_version="0.0.3",
                          made_on=date(2026, 12, 18), **extra)
    return {s.key: s for s in build_sections(facts_of(inputs))}


def _text(section) -> str:
    if section is None:
        return ""
    out = []
    for block in section.blocks:
        if isinstance(block, Paragraph):
            out.append(block.text)
        elif isinstance(block, Items):
            out += [" ".join(c.text for c in item) for item in block.items]
        elif isinstance(block, Table):
            out += [" ".join(c.text for c in row) for row in block.rows]
    return "\n".join(out)


def _numbers(sections, kind):
    return [b.number for s in sections.values() for b in s.blocks if isinstance(b, kind)]


def test_the_sections_come_in_reading_order(example):
    keys = list(_sections(example))
    assert keys[0] == "heads-up"
    assert keys[-1] == "closing"
    assert keys.index("choices") < keys.index("tools") < keys.index("methods") \
        < keys.index("references")


def test_tables_and_figures_are_numbered_from_one_without_gaps(example):
    sections = _sections(example)
    assert "changes" not in sections and "run" not in sections
    tables, figures = _numbers(sections, Table), _numbers(sections, Figure)
    assert tables and tables == list(range(1, len(tables) + 1))
    assert figures == [1]


def test_an_undecided_choice_is_a_heads_up(example, monkeypatch):
    """Only what still needs a person, as the app counts it (`open_questions`): the example's one
    undecided value is left to the tool's default, so it is made to need one here."""
    from comeni_core.artifact import questions

    assert "still needs your decision" not in _text(_sections(example)["heads-up"])
    monkeypatch.setattr(questions, "OMITTABLE", frozenset())
    assert "1 choice still needs your decision: seq_platform for star_align" in _text(
        _sections(example)["heads-up"])


def test_no_ai_choice_means_no_ai_heads_up(example):
    assert "made by the AI" not in _text(_sections(example)["heads-up"])


def test_an_unchecked_ai_choice_is_a_heads_up_and_a_checked_one_is_not(example):
    step = next(s for s in example.steps if s.id == "star_align")
    i, setting = next((i, s) for i, s in enumerate(step.settings) if s.at_run is None)
    changed_step = step.model_copy(update={"settings": [
        *step.settings[:i], setting.model_copy(update={"why": setting.why.model_copy(
            update={"source": ValueSource.MODEL})}), *step.settings[i + 1:]]})
    changed = example.model_copy(update={
        "steps": [changed_step if s.id == "star_align" else s for s in example.steps],
        "ai": AiProvenance(available=[AiPoint.TIER_4], used=[AiPoint.TIER_4])})
    assert "1 choice was made by the AI" in _text(_sections(changed)["heads-up"])
    checked = changed.model_copy(update={"ai_choices": [AiChoice(
        node="star_align", what=f"set {setting.name} to {setting.value}", reviewed=True)]})
    assert "made by the AI" not in _text(_sections(checked)["heads-up"])
    assert "Checked by you" in _text(_sections(checked)["choices"])


def test_a_step_without_a_tool_note_says_so_and_is_not_cited(example):
    about = example.about.model_copy(update={"tools": [
        t for t in example.about.tools if t.id != "nf-core/samtools"]})
    sections = _sections(example.model_copy(update={"about": about}))
    assert "No description is recorded for this tool." in _text(sections["steps"])
    assert "SAMtools" not in _text(sections["references"])


def test_the_methods_and_references_number_the_same_sources(example):
    sections = _sections(example)
    methods, references = _text(sections["methods"]), _text(sections["references"])
    assert "STAR [" in methods
    star = next(line for line in references.splitlines() if line.startswith("STAR."))
    number = methods.split("STAR [", 1)[1].split("]", 1)[0]
    entries = references.splitlines()
    assert entries[int(number) - 1] == star


def test_without_about_the_heads_up_says_to_build_again(example):
    sections = _sections(example.model_copy(update={"about": None}))
    assert "build it again to include them" in _text(sections["heads-up"])
    assert _text(sections["references"]).splitlines() == [
        "Comeni, version 0.0.3 (software). https://github.com/comeni-project/Comeni-Labs"]


def test_the_closing_note_is_the_fixed_text(example):
    assert _text(_sections(example)["closing"]) == (
        "Curated tools are reference material for a laboratory to validate. This pipeline is "
        "not a validated clinical test.")


def test_the_pipeline_file_is_offered_when_given(example, example_text):
    from comeni_report.sections.base import Download

    rerun = _sections(example, pipeline_text=example_text)["rerun"]
    (download,) = [b for b in rerun.blocks if isinstance(b, Download)]
    assert download.filename == "pipeline.yml"


def test_nothing_to_check_says_so(example):
    """Said, not left out (#619): an empty list would read as a page that forgot to look."""
    quiet = example.model_copy(update={"decisions": [], "steps": [
        s.model_copy(update={"settings": []}) for s in example.steps]})
    heads_up = _text(_sections(quiet)["heads-up"])
    assert heads_up.startswith("Nothing here needs checking")


def test_your_choices_are_listed_once_under_what_you_changed(example):
    step = next(s for s in example.steps if s.id == "star_align")
    i = next(i for i, s in enumerate(step.settings) if s.at_run is None)
    setting = step.settings[i]
    changed_step = step.model_copy(update={"settings": [
        *step.settings[:i], setting.model_copy(update={"why": setting.why.model_copy(
            update={"source": ValueSource.SAID})}), *step.settings[i + 1:]]})
    sections = _sections(example.model_copy(update={
        "steps": [changed_step if s.id == "star_align" else s for s in example.steps]}))
    assert setting.name in _text(sections["changes"])
    assert setting.name not in _text(sections["choices"])
    assert "What you changed" in _text(sections["choices"])


def test_a_premise_heads_up_uses_plain_words(example):
    """Review #10: a tool choice reads `which tool`, never the internal `tool`."""
    from comeni_core.goal.premise import PremiseOrigin, PremiseRecord

    step = next(s for s in example.steps if s.id == "star_align")
    weak = PremiseRecord(id="read_length", value=150, origin=PremiseOrigin.UNMEASURED)
    changed_step = step.model_copy(update={"why": step.why.model_copy(update={"premise": [weak]})})
    sections = _sections(example.model_copy(update={
        "steps": [changed_step if s.id == "star_align" else s for s in example.steps]}))
    text = _text(sections["heads-up"])
    assert "STAR (align), which tool: rests on a fact that was not measured" in text
