"""How each value stands is said once, by the server (audit 4, X12): the step card worked it out
again and listed an optional unanswered value twice, once as "settled by a rule"."""

from mendel_api.services.build import Standing, groups_of, standing_of


def test_each_value_has_one_standing():
    assert standing_of(tier=4, optional=False, evidence=None, open=True) is Standing.OPEN
    assert standing_of(tier=4, optional=True, evidence=None, open=False) is Standing.OPTIONAL
    assert standing_of(tier=3, optional=False, evidence="measured", open=False) is Standing.MEASURED
    assert standing_of(tier=3, optional=False, evidence="read_by_ai", open=False) is Standing.READ
    assert standing_of(tier=3, optional=False, evidence="not_measured", open=False) \
        is Standing.SETTLED
    assert standing_of(tier=1, optional=False, evidence=None, open=False) is Standing.SETTLED


def test_an_optional_value_is_in_exactly_one_group():
    groups = groups_of([("trim", Standing.OPTIONAL), ("memory", Standing.SETTLED)])
    assert [(g.standing, g.names) for g in groups if g.names] == [
        (Standing.OPTIONAL, ["trim"]), (Standing.SETTLED, ["memory"])]


def test_every_standing_has_a_heading_and_a_group_in_order():
    assert all(s.heading for s in Standing)
    assert [g.standing for g in groups_of([])] == list(Standing)
