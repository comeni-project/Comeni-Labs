"""Report facts: everything the report states, worked out once from the pipeline (and a run)."""

from datetime import date

from comeni_core.artifact.pipeline import AiChoice, AiPoint, AiProvenance
from comeni_core.plan.tiers import Tier, ValueSource
from comeni_report.facts import ReportInputs, facts_of
from comeni_report.wording import AI, UNDECIDED, YOU


def _inputs(pipeline, **extra) -> ReportInputs:
    return ReportInputs(pipeline=pipeline, name="RNA-seq counts", comeni_version="0.0.3",
                        made_on=date(2026, 12, 18), **extra)


def _with_setting_why(pipeline, step_id, **why):
    """The first setting of a step with its `why` changed; a model's choice comes with an AI
    point recorded as available, as a real build that consulted one would (MD0225)."""
    if why.get("source") is ValueSource.MODEL:
        pipeline = pipeline.model_copy(update={"ai": AiProvenance(
            available=[AiPoint.TIER_4], used=[AiPoint.TIER_4])})
    steps = []
    for step in pipeline.steps:
        if step.id == step_id:
            i = next(i for i, s in enumerate(step.settings) if s.at_run is None)
            first = step.settings[i]
            settings = [*step.settings[:i],
                        first.model_copy(update={"why": first.why.model_copy(update=why)}),
                        *step.settings[i + 1:]]
            step = step.model_copy(update={"settings": settings})
        steps.append(step)
    return pipeline.model_copy(update={"steps": steps})


def test_the_facts_are_the_same_every_time(example):
    assert facts_of(_inputs(example)) == facts_of(_inputs(example))


def test_every_step_is_listed_in_pipeline_order_with_its_tool(example):
    facts = facts_of(_inputs(example))
    assert [s.id for s in facts.steps] == [s.id for s in example.steps]
    star = next(s for s in facts.steps if s.id == "star_align")
    assert star.tool == "STAR (align)"
    assert star.description


def test_choices_follow_step_order(example):
    facts = facts_of(_inputs(example))
    order = {s.id: i for i, s in enumerate(example.steps)}
    stepped = [d for d in facts.decisions if d.step in order]
    assert stepped
    assert [order[d.step] for d in stepped] == sorted(order[d.step] for d in stepped)


def test_an_undecided_choice_is_grouped_as_undecided(example):
    facts = facts_of(_inputs(example))
    assert any(d.group == UNDECIDED for d in facts.decisions)


def test_an_ai_choice_is_grouped_for_checking_and_carries_the_rule_it_replaced(example):
    from comeni_core.plan.ir import Overrode

    changed = _with_setting_why(example, "star_align", source=ValueSource.MODEL,
                                tier=Tier.AMBIGUOUS,
                                overrode=Overrode(rule="a rule", value=3, cite="doc"))
    ai = [d for d in facts_of(_inputs(changed)).decisions if d.group == AI]
    assert ai
    assert ai[0].overrode and "a rule" in ai[0].overrode
    assert ai[0].checked is False


def test_a_reviewed_ai_choice_is_marked_checked(example):
    step = next(s for s in example.steps if s.id == "star_align")
    setting = next(s for s in step.settings if s.at_run is None)
    changed = _with_setting_why(example, "star_align", source=ValueSource.MODEL)
    changed = changed.model_copy(update={"ai_choices": [
        AiChoice(node="star_align", what=f"set {setting.name} to {setting.value}", reviewed=True)]})
    ai = [d for d in facts_of(_inputs(changed)).decisions if d.group == AI]
    assert ai and all(d.checked for d in ai)


def test_a_person_choice_is_grouped_as_yours(example):
    changed = _with_setting_why(example, "star_align", source=ValueSource.SAID)
    assert any(d.group == YOU for d in facts_of(_inputs(changed)).decisions)


def test_the_data_is_described_by_its_stated_facts(example):
    facts = facts_of(_inputs(example))
    labels = [f.label for f in facts.inputs]
    assert "Read length" in labels
    assert facts.inputs_given


def test_without_about_the_facts_say_so(example):
    facts = facts_of(_inputs(example.model_copy(update={"about": None})))
    assert facts.has_about is False
    assert facts.tools == []
    assert all(s.description is None for s in facts.steps)


def test_a_producer_record_for_a_step_is_not_listed_again(example):
    """Review #3: the build keys a producer record by the type it produces
    (`producer:alignment.bam`), not by the step; it is the step's tool choice."""
    from comeni_core.plan.decision import ProducerDecision

    step = next(s for s in example.steps if s.id == "star_align")
    record = ProducerDecision(key="producer:alignment.bam", subject="producer:alignment.bam",
                              reason="drawn", confidence=1.0, resolved_by="a person",
                              tier=Tier.STRUCTURAL, candidates=[step.module.contract_id],
                              chosen=step.module.contract_id)
    facts = facts_of(_inputs(example.model_copy(update={"decisions": [record]})))
    assert not [d for d in facts.decisions if d.kind == "decision"]


def test_a_setting_record_names_its_step_and_setting(example):
    """Review #3: a record keyed `<step>.<setting>` that no step lists sits under that step."""
    from comeni_core.plan.decision import ParamDecision

    record = ParamDecision(key="star_align.not_a_listed_setting", subject="not_a_listed_setting",
                           reason="nobody", confidence=0.0, resolved_by="flag-only",
                           tier=Tier.AMBIGUOUS, candidates=[None], chosen=None)
    facts = facts_of(_inputs(example.model_copy(update={"decisions": [record]})))
    (row,) = [d for d in facts.decisions if d.kind == "decision"]
    assert (row.step, row.what) == ("star_align", "not_a_listed_setting")


def test_a_reviewed_ai_step_is_checked(example):
    """Review #4: the agent records adding a step as `chose …`; reviewed, it is checked."""
    step = next(s for s in example.steps if s.presence is not None)
    changed_step = step.model_copy(update={"presence": step.presence.model_copy(
        update={"source": ValueSource.MODEL})})
    changed = example.model_copy(update={
        "steps": [changed_step if s.id == step.id else s for s in example.steps],
        "ai": AiProvenance(available=[AiPoint.TIER_4], used=[AiPoint.TIER_4]),
        "ai_choices": [AiChoice(node=step.id, what=f"chose {step.module.contract_id}",
                                reviewed=True)]})
    presence = [d for d in facts_of(_inputs(changed)).decisions
                if d.step == step.id and d.kind == "presence"]
    assert presence and presence[0].checked


def test_two_steps_of_one_tool_are_told_apart(example):
    facts = facts_of(_inputs(example))
    stars = [s.tool for s in facts.steps if s.module.startswith("nf-core/star/")]
    assert len(stars) == 2
    assert len(set(stars)) == 2
    assert all(t.startswith("STAR (") for t in stars)
