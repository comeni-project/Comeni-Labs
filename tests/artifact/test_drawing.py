"""The canvas's drawing is made from a build, and shows all its steps and the AI's values."""

import pytest
from comeni_core.artifact.pipeline import AiPoint, AiProvenance
from mendel_api.services import blueprint
from mendel_authoring.drawing import drawn
from support.goals import GOALS

MODEL_THERE = AiProvenance(available=[AiPoint.PROMPT, AiPoint.TIER_4], used=[AiPoint.PROMPT])


@pytest.fixture(scope="module")
def build():
    made, _ = blueprint.resolve(GOALS["the AI's value"], ai=MODEL_THERE)
    return made


def test_it_shows_every_step_and_every_wire(build):
    graph = drawn(build)
    assert [n.id for n in graph.nodes] == build.order and build.order
    wired = {(i.source, f"{s.id}.{i.port}") for s in build.pipeline.steps for i in s.inputs
             if i.source}
    assert wired
    assert {(f"{e.from_node}.{e.from_port}", f"{e.to_node}.{e.to_port}")
            for e in graph.edges} == wired


def test_it_carries_the_values_the_ai_set_and_no_others(build):
    assert [(n.id, p.name, p.value) for n in drawn(build).nodes for p in n.params] == [
        ("star_align", "seq_platform", "ILLUMINA")]


def test_the_pipeline_says_the_ai_settled_something(build):
    assert build.pipeline.ai.used == [AiPoint.PROMPT, AiPoint.TIER_4]
    [record] = [d for d in build.pipeline.decisions if d.key == "star_align.seq_platform"]
    assert (record.model_override, record.model_override_by) == ("ILLUMINA", "builder-agent")


def test_an_ai_value_over_a_rule_keeps_what_the_rule_said():
    made, _ = blueprint.resolve(GOALS["the AI over a rule"], ai=MODEL_THERE)
    [record] = [d for d in made.pipeline.decisions
                if d.key == "star_genomegenerate.sa_index_nbases"]
    assert record.model_override == record.chosen == 9
