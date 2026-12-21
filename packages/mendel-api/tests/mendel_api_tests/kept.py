"""A real kept pipeline in a temporary folder, with no database: the engine's build of the example
RNA-seq goal, as the app keeps it."""

import pytest
from mendel_api.services import blueprint, bundle, drafts
from mendel_authoring.drawing import drawn
from mendel_resolver.goal import Goal
from support.example import example_mapping


@pytest.fixture
def kept(monkeypatch, tmp_path):
    """A real kept pipeline under `tmp_path/a-draft`, with both services pointed at it."""
    build, _ = blueprint.resolve(Goal.model_validate(example_mapping()))
    monkeypatch.setattr(drafts, "_load",
                        lambda draft_id: drafts.Stored(drawn(build), build=build))
    monkeypatch.setattr(drafts, "_output_root", lambda: tmp_path)
    monkeypatch.setattr(bundle, "_directory", lambda draft_id: tmp_path / draft_id)
    monkeypatch.setattr(drafts, "_record_kept", lambda *recorded: None)
    drafts.keep("a-draft")
    return "a-draft"
