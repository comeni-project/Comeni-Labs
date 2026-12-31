"""Retention menu declarations and scheduler day conversion share one vocabulary."""

from comeni_core.settings import CATALOGUE
from comeni_core.settings.retention import days

DEFAULTS = {
    "retention_runs.work_succeeded_days": "0",
    "retention_runs.work_failed_days": "7",
    "retention_runs.runs_days": "keep",
    "retention.model_replies_days": "30",
    "retention.drafts_days": "keep",
}


def _settings():
    return {s.key: s for sec in CATALOGUE.sections for s in sec.settings}


def test_every_category_is_on_the_menu_with_its_default():
    found = {k: s.default for k, s in _settings().items() if k.startswith("retention")}
    assert found == DEFAULTS


def test_the_two_sections_sit_side_by_side_and_wiener_serves_its_own():
    sections = {s.key: s for s in CATALOGUE.sections}
    assert sections["retention"].served_by == "mendel"
    assert sections["retention_runs"].served_by == "wiener"
    keys = [s.key for s in CATALOGUE.sections]
    assert keys.index("retention_runs") == keys.index("retention") + 1
    assert keys.index("retention") > keys.index("models")


def test_every_limit_lies_on_one_time_axis_from_end_of_run_to_forever():
    """#700: one axis for every kind of file, so their bars line up; a point is named short on the
    axis and said as a sentence under the row."""
    axes = {k: [o.value for o in s.options] for k, s in _settings().items() if k in DEFAULTS}
    assert set(map(tuple, axes.values())) == {("0", "1", "7", "30", "90", "365", "keep")}
    options = {o.value: o for o in _settings()["retention_runs.work_failed_days"].options}
    named = (options["0"].label, options["7"].label, options["keep"].label)
    assert named == ("End of run", "7 days", "Forever")
    assert options["7"].description == "deleted after 7 days"
    assert options["keep"].description == "kept until you delete it"


def test_end_of_run_is_offered_only_for_what_a_run_leaves_behind():
    for key in DEFAULTS:
        end = next(o for o in _settings()[key].options if o.value == "0")
        not_a_run = ("retention.model_replies_days", "retention.drafts_days",
                     "retention_runs.runs_days")
        assert bool(end.designed) == (key in not_a_run), key


def test_each_limit_says_what_goes_and_what_stays():
    for key in DEFAULTS:
        then = _settings()[key].consequence
        assert then and any(stem in then.lower() for stem in ("keep", "kept", "delet")), key


def test_days_reads_a_choice():
    assert days("keep") is None and days("0") == 0 and days("30") == 30
