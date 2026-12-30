"""When a run is called lost is a person's choice in Settings, read at each check (2026-12-30).

It was `WIENER_LOST_AFTER_MS`-style configuration a release never passed: a run with one task
quiet for over half an hour ended as lost, and nothing in the app or the installer could change
that. Pure: the installation is stood in for.
"""

from comeni_core.settings import catalogue
from comeni_core.settings.declare import Kind


def test_when_a_run_is_called_lost_is_a_setting_a_person_can_change():
    setting = catalogue.LOST_AFTER
    assert setting.kind is Kind.CHOICE and setting.unavailable is None
    minutes = [option.value for option in setting.options]
    assert minutes and setting.default == "30" and "1440" in minutes
    assert catalogue.LOST_AFTER in catalogue.RUNNING.settings


def test_the_worker_reads_the_chosen_window_each_time(monkeypatch):
    from wiener_api.services import installation as installed

    class Chosen:
        def get(self, setting):
            assert setting is catalogue.LOST_AFTER
            return "120"

    monkeypatch.setattr(installed, "installation", lambda: Chosen())
    assert installed.lost_after_ms() == 120 * 60 * 1000


def test_a_value_that_is_not_minutes_falls_back_to_half_an_hour(monkeypatch):
    from wiener_api.services import installation as installed

    class Odd:
        def get(self, setting):
            return "soon"

    monkeypatch.setattr(installed, "installation", lambda: Odd())
    assert installed.lost_after_ms() == 30 * 60 * 1000
