"""Every real declaration, held to the spec's rules, and the served menu as a golden file."""

import json
import os
from pathlib import Path

import pytest
from comeni_core.settings import (
    CATALOGUE,
    Designed,
    Installation,
    Kind,
    Setting,
    Source,
    resolve,
)
from comeni_core.settings.catalogue import BUILDING, EXPLAIN, PACING, TIER4_ANSWERS
from pydantic import ValidationError

GOLDEN = Path(__file__).parent / "golden" / "settings-menu.json"


class Empty:
    def values(self):
        return {}

    def put(self, key, value, by):
        raise AssertionError("the golden menu never writes")


def test_the_catalogue_is_not_empty():
    assert CATALOGUE.settings(), "no setting is declared — every test below would pass on nothing"


def test_every_setting_has_a_legal_default():
    for setting in CATALOGUE.settings():
        if setting.kind not in (Kind.SECRET, Kind.READONLY):
            assert setting.check(setting.default) == setting.default


def _with_fields(settings):
    for setting in settings:
        yield setting
        yield from setting.fields


def test_descriptions_are_one_plain_line():
    """The page shows a description under each label (#694): one line, never a paragraph."""
    described = list(_with_fields(CATALOGUE.settings()))
    assert len(described) > 40
    for setting in described:
        assert 20 <= len(setting.description) <= 200, (setting.key, len(setting.description))
        assert "\n" not in setting.description, setting.key


def test_every_changeable_setting_says_what_changing_it_does():
    """The (?) card's *If you change it* (#694, #697) is declared, never improvised by the page."""
    changeable = [s for s in CATALOGUE.settings() if s.kind is not Kind.READONLY]
    assert changeable
    missing = [s.key for s in changeable if not s.consequence]
    assert missing == []


def test_every_locked_setting_says_why_with_and_without_env():
    for setting in CATALOGUE.settings():
        for env in ({}, {setting.env: "x"} if setting.env else {}):
            got = resolve(setting, {}, env, secrets_available=False)
            assert not got.locked or got.reason is not None, setting.key


def test_the_served_menu_matches_the_golden_file():
    """A renamed key or reworded description shows up as a reviewable diff. Regenerate with
    SETTINGS_GOLDEN=update, and READ the diff before committing it."""
    produced = Installation(CATALOGUE, Empty(), {}).menu().model_dump_json(indent=2) + "\n"
    if os.environ.get("SETTINGS_GOLDEN") == "update":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(produced)
    assert json.loads(produced) == json.loads(GOLDEN.read_text())


def test_building_sits_between_appearance_and_models():
    assert [s.key for s in CATALOGUE.sections][:3] == ["appearance", "building", "models"]
    assert BUILDING.settings == (PACING, EXPLAIN, TIER4_ANSWERS)


def test_pacing_is_live_and_an_env_pin_wins_over_the_stored_value():
    """Pacing is active, and an environment pin outranks stored configuration."""
    got = resolve(
        PACING, {"building.pacing": "together"}, {"COMENI_BUILD_PACING": "stop_where_needed"}
    )
    assert (got.value, got.source, got.locked) == ("stop_where_needed", Source.ENVIRONMENT, True)


def test_tier4_shows_todays_behaviour_designed():
    got = resolve(TIER4_ANSWERS, {}, {})
    assert got.value == "stop" and isinstance(got.reason, Designed)


def test_every_section_says_in_a_line_what_it_holds():
    """Every section supplies a concise user-facing introduction."""
    assert CATALOGUE.sections, "no section is declared — this test is measuring nothing"
    for section in CATALOGUE.sections:
        assert 20 <= len(section.lede) <= 140, section.key


def test_a_default_cannot_be_a_designed_option():
    import pytest
    from comeni_core.settings.declare import Setting

    with pytest.raises(ValueError, match="must be built"):
        Setting.choice(
            key="x.y", label="Y", description="Which of two things this setting picks.",
            default="b",
            options=[("a", "A"), ("b", "B")], designed={"b": "issue 1"},
        )


def test_the_author_is_a_text_setting_under_system_pinned_by_its_env():
    """The system author is text and can be pinned by the installation environment."""
    from comeni_core.settings.declare import Kind

    setting = CATALOGUE.setting("system.author")
    assert setting.kind is Kind.TEXT and setting.env == "COMENI_AUTHOR"
    assert CATALOGUE.section_of("system.author").key == "system"


def test_explain_each_question_is_kept_by_the_browser_and_starts_open():
    """Question explanations are a browser-local presentation preference."""
    from comeni_core.settings.catalogue import BUILDING
    from comeni_core.settings.declare import Where

    setting = next(s for s in BUILDING.settings if s.key == "building.explain")
    assert setting.where is Where.BROWSER
    assert setting.default == "open"
    assert [o.value for o in setting.options] == ["open", "collapsed"]


def test_every_setting_says_how_it_is_drawn():
    """One control per setting, declared or derived from its kind (#695): the page draws it from
    one registry and never asks which setting it is."""
    controls = {s.key: s.control for s in CATALOGUE.settings()}
    assert controls and all(controls.values())
    assert controls["building.pacing"] == "cards"
    assert controls["appearance.theme"] == "previews"
    assert controls["running.lost_after"] == "sentence"
    for key in ("retention.model_replies_days", "retention.drafts_days",
                "retention_runs.work_succeeded_days", "retention_runs.work_failed_days",
                "retention_runs.runs_days"):
        assert controls[key] == "timeline", key
    assert controls["models.connections"] == "connections"
    assert controls["running.runners"] == "runners"
    assert controls["running.sources"] == "sources"
    assert controls["system.versions"] == "report"
    assert controls["models.default"] == "model"


def test_a_control_must_suit_its_kind():
    with pytest.raises(ValidationError, match="cannot draw a choice"):
        Setting.choice(key="x.y", label="Y", description="Which of two things this setting picks.",
                       options=[("a", "A"), ("b", "B")], default="a", control="runners")


def test_pacing_cards_each_say_what_they_mean():
    assert all(o.description for o in PACING.options)


def test_every_section_belongs_to_a_page_in_the_boards_order():
    """The page's structure is declared, not kept by the browser (#696)."""
    pages = [p.key for p in CATALOGUE.pages]
    assert pages == ["models", "running", "data", "building", "appearance", "registry", "install"]
    for section in CATALOGUE.sections:
        assert section.page in pages, section.key


def test_each_summary_tile_shows_a_setting_of_its_own_page():
    tiles = [p for p in CATALOGUE.pages if p.tile]
    assert [p.key for p in tiles] == ["models", "running", "data"]
    for page in tiles:
        assert CATALOGUE.section_of(page.tile).page == page.key, page.key


def test_the_tasks_open_under_one_disclosure_and_say_where_their_text_goes():
    """#698: the per-task models sit behind *Pick a model per task*; where each one's text goes is
    a note on its row, not a second list."""
    from comeni_core.settings.catalogue import PURPOSE_SETTINGS

    assert PURPOSE_SETTINGS
    assert {s.group for s in PURPOSE_SETTINGS} == {"Pick a model per task"}
    assert "privacy.where" not in {s.key for s in CATALOGUE.settings()}


def test_the_registry_version_is_a_sentence_with_its_button_and_the_rest_is_detail():
    """#701: the version in use is the release row's note, not a row of its own."""
    keys = {s.key: s for s in CATALOGUE.settings()}
    assert keys["registry.release"].control == "release"
    assert "registry.release_in_use" not in keys
    detail = {k for k, s in keys.items() if s.group == "Technical details"}
    assert {"registry.root", "registry.layers", "system.versions",
            "system.database", "system.redis", "system.model"} <= detail


def test_the_forge_and_developer_sections_need_the_forge_switched_on():
    sections = {s.key: s for s in CATALOGUE.sections}
    assert sections["forge"].requires == "COMENI_FORGE"
    assert sections["dev"].requires == "COMENI_FORGE"
    shown = lambda env: {s.key for s in Installation(CATALOGUE, Empty(), env).menu().sections}  # noqa: E731
    assert "forge" not in shown({}) and "dev" not in shown({})
    assert {"forge", "dev"} <= shown({"COMENI_FORGE": "on"})


def test_each_sections_technical_rows_sit_together_so_they_fold_as_one():
    for section in CATALOGUE.sections:
        groups = [s.group for s in section.settings]
        seen = [g for i, g in enumerate(groups) if g and (i == 0 or groups[i - 1] != g)]
        assert len(seen) == len(set(seen)), (section.key, groups)


def test_the_setup_card_and_finished_tours_are_kept_for_the_install():
    from comeni_core.settings.catalogue import DETAILS

    card = CATALOGUE.setting("system.setup_card")
    assert card.kind == Kind.TOGGLE and card.default is True
    assert card.label == "Setup card on Home"
    tours = CATALOGUE.setting("system.tours_finished")
    assert tours.kind == Kind.TEXT and tours.default == "" and tours.group == DETAILS


def test_the_data_folders_are_reported_in_this_install():
    assert CATALOGUE.setting("system.data_folders").kind == Kind.READONLY


def test_publishing_shows_only_with_the_forge_and_keeps_the_token_secret():
    from comeni_core.settings.catalogue import PUBLISHING

    assert PUBLISHING.requires == "COMENI_FORGE" and PUBLISHING.page == "registry"
    token = CATALOGUE.setting("publishing.github_token")
    assert token.kind == Kind.SECRET and token.env == "COMENI_FORGE_GITHUB_TOKEN"
    assert token.label == "GitHub token for the forge"
    repo = CATALOGUE.setting("publishing.repository")
    assert repo.default == "comeni-project/comeni-registry" and repo.env == "MENDEL_REGISTRY_REPO"
    assert "registry.github" not in {s.key for s in CATALOGUE.settings()}
