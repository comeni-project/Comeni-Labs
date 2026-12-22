"""A build is read and written through its owner (audit 4, X17): the agent walked it as a dict
and wrote the placement onto the row outside the draft's lock."""

from mendel_api.services import builds
from mendel_api_tests.building import built
from mendel_api_tests.building import clean as clean


def test_the_steps_are_typed_and_placing_them_keeps_the_build(clean):
    case = built()
    steps = builds.steps(case.draft_id)
    assert steps and all(step.module.contract_id for step in steps)
    builds.place(case.draft_id, {steps[0].id: (10, 20)})
    after = builds.current(case.draft_id)
    assert after.placed == {steps[0].id: (10, 20)}
    assert [s.id for s in after.pipeline.steps] == [s.id for s in steps]
    assert builds.built(case.draft_id)
