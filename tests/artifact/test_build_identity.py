"""A build's identity covers the whole pipeline (audit 3): whatever the engine decided, a change to
it is another build."""

import pytest
from comeni_core.artifact.pipeline import AiPoint, AiProvenance
from mendel_api.services import blueprint
from support.contracts import every_field_counts, survives_storage
from support.goals import GOALS

MODEL_THERE = AiProvenance(available=[AiPoint.PROMPT, AiPoint.TIER_4], used=[AiPoint.PROMPT])


@pytest.fixture(scope="module")
def build():
    made, _ = blueprint.resolve(GOALS["read length varies"])
    return made


def test_every_field_counts(build):
    assert every_field_counts(build) > 150


def test_it_survives_storage(build):
    survives_storage(build)


@pytest.mark.parametrize("name", GOALS)
def test_the_same_decisions_build_the_same_thing(name):
    first, _ = blueprint.resolve(GOALS[name], ai=MODEL_THERE)
    again, _ = blueprint.resolve(GOALS[name], ai=MODEL_THERE)
    assert first.identity == again.identity
