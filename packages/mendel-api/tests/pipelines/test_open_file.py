"""A saved pipeline.yml opened again as an analysis (#521)."""

import pytest
from fastapi.testclient import TestClient
from mendel_agent.main import create_app
from mendel_api.settings import settings
from mendel_api_tests.database import reachable

pytestmark = pytest.mark.skipif(not reachable(), reason="needs throwaway Postgres")


@pytest.fixture
def saved(authoring_case, tmp_path, monkeypatch) -> str:
    """The example pipeline, built by the builder and kept: the text a person would save."""
    from mendel_api.services import drafts, session

    monkeypatch.setattr(settings, "draft_root", tmp_path / "drafts")
    path = drafts.keep(authoring_case.draft_id, ai=session.ai_for_draft(authoring_case.draft_id))
    return path.read_text()


@pytest.fixture
def client():
    return TestClient(create_app(), raise_server_exceptions=False)


def test_a_saved_pipeline_opens_kept_as_it_was_saved(saved, client):
    from mendel_api.services import bundle, drafts

    opened = client.post("/api/pipeline/drafts/import", json={"text": saved})
    assert opened.status_code == 201, opened.text
    body = opened.json()
    assert body["kept"] is True and body["differences"] == []
    assert drafts.artifact_path(body["draft_id"]).read_text() == saved
    assert bundle.of(body["draft_id"])
    [row] = [r for r in drafts.list_drafts()[0] if r.id == body["draft_id"]]
    assert row.kept and not row.changed_since_kept
    assert row.name == "Gene counts matrix"


def test_a_file_whose_values_moved_is_opened_rebuilt_and_says_what_moved(saved, client):
    from comeni_core import yaml_strict
    from comeni_core.artifact.pipeline import Pipeline
    from mendel_api.services import drafts
    from mendel_compiler.pipeline_file import dump

    pipeline = Pipeline.model_validate(yaml_strict.loads(saved))
    index, step = next((i, s) for i, s in enumerate(pipeline.steps)
                       if any(isinstance(t.value, int) for t in s.settings))
    setting = next(s for s in step.settings if isinstance(s.value, int))
    steps = list(pipeline.steps)
    settings_ = [s.model_copy(update={"value": s.value + 1}) if s is setting else s
                 for s in step.settings]
    steps[index] = step.model_copy(update={"settings": settings_})
    rebuilt_elsewhere = pipeline.model_copy(update={"steps": steps})

    opened = client.post("/api/pipeline/drafts/import", json={"text": dump(rebuilt_elsewhere)})
    assert opened.status_code == 201, opened.text
    body = opened.json()
    assert body["kept"] is False
    assert f"{step.id}.{setting.name}: {setting.value + 1!r} in the file, {setting.value!r} now" \
        in body["differences"]
    assert drafts.artifact_path(body["draft_id"]) is None


@pytest.mark.parametrize("text", ["- a list\n- not a pipeline\n", "intent: [", "version: 11\n"])
def test_what_is_not_a_pipeline_file_is_refused_with_a_reason(clean, client, text):
    refused = client.post("/api/pipeline/drafts/import", json={"text": text})
    assert refused.status_code == 422
    assert refused.json()["detail"]


def test_a_file_too_large_is_refused(clean, client):
    from mendel_api.services import imported

    refused = client.post("/api/pipeline/drafts/import", json={"text": "#" * (imported.LIMIT + 1)})
    assert refused.status_code == 422


def test_the_name_sent_with_the_file_is_the_analysis_name(saved, client):
    from mendel_api.services import drafts

    opened = client.post("/api/pipeline/drafts/import", json={"text": saved, "name": "liver"})
    assert drafts.read(opened.json()["draft_id"]).name == "liver"
