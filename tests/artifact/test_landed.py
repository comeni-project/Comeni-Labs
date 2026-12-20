"""Every choice is in the pipeline, or is named with the reason it is not."""

import pytest
from comeni_core.artifact.landed import CHOICES, NOT_LOOKED_FOR, not_applied
from comeni_core.goal.asked import Constraints
from mendel_api.services import blueprint
from support.goals import GOALS, HISAT, MODEL_THERE

STAR = "nf-core/star/align@2.7.11b"
FASTQC = "nf-core/fastqc@0.12.1"


def _build(name="everything known", **constraints):
    goal = GOALS[name]
    wanted = goal.constraints.model_copy(update=Constraints.model_validate(constraints).model_dump(
        include=set(constraints)) and {k: getattr(Constraints.model_validate(constraints), k)
                                       for k in constraints})
    made, _ = blueprint.resolve(goal.model_copy(update={"constraints": wanted}), ai=MODEL_THERE)
    return made


@pytest.mark.parametrize("name", GOALS)
def test_nothing_is_reported_when_every_choice_lands(name):
    made, _ = blueprint.resolve(GOALS[name], ai=MODEL_THERE)
    assert not_applied(made) == []


def test_every_kind_of_choice_is_looked_for_or_says_why_not():
    looked_for = {kind.field for kind in CHOICES}
    assert looked_for | set(NOT_LOOKED_FOR) == set(Constraints.model_fields)
    assert not looked_for & set(NOT_LOOKED_FOR) and all(NOT_LOOKED_FOR.values())


def _lost(build, **steps):
    """`build` as if the engine had dropped something from its steps."""
    made = [step.model_copy(update=steps.get(step.id, {})) for step in build.pipeline.steps]
    return build.model_copy(update={"pipeline": build.pipeline.model_copy(
        update={"steps": made})})


def test_a_value_lost_on_the_way_is_named():
    """The fault audit 1 found, as it would now be seen."""
    build = _build(params=[{"name": "min_mqs", "value": 10}])
    assert not_applied(build) == []
    counts = build.step("subread_featurecounts")
    lost = _lost(build, subread_featurecounts={"settings": [
        s.model_copy(update={"value": 0}) if s.name == "min_mqs" else s for s in counts.settings]})
    [found] = not_applied(lost)
    assert found.choice == "min_mqs = 10" and found.why == "its steps have 0"
    assert found.said().startswith("MD0349: ")


def test_a_value_for_a_step_that_is_not_needed_says_so():
    [found] = not_applied(_build("alignments only", params=[{"name": "min_mqs", "value": 10}]))
    assert found.why == "no step in it has that setting"


def test_a_tool_that_was_not_used_is_named():
    site = {"type_id": "alignment.bam", "states": []}
    build = _build(producers=[{"site": site, "contract": HISAT}])
    assert not_applied(build) == []
    other = _build().model_copy(update={"pipeline": _build().pipeline.model_copy(
        update={"intent": build.pipeline.intent})})
    [found] = not_applied(other)
    assert HISAT in found.choice and STAR in found.why


def test_an_exclusion_that_was_ignored_is_named():
    plain = _build()
    site = plain.sites["star_align"].model_dump(mode="json")
    wanted = _build(exclusions=[{"site": site, "contract": STAR}])
    assert not_applied(wanted) == []
    ignored = plain.model_copy(update={"pipeline": plain.pipeline.model_copy(
        update={"intent": wanted.pipeline.intent})})
    [found] = not_applied(ignored)
    assert found.why == "it is still used"
