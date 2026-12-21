"""Every draft writer shares revision checks and one transaction stamp."""

from importlib import import_module

import pytest
from comeni_core.plan.draft import DraftGraph, DraftNode
from mendel_api.db import session_scope, transaction
from mendel_api.services import blueprint, drafts
from mendel_api_tests.database import reachable
from support.goals import GOALS

pytestmark = pytest.mark.skipif(not reachable(), reason="needs throwaway Postgres")


def _service():
    return import_module("mendel_api.services.draft_mutations")


def _graph():
    return DraftGraph(nodes=[DraftNode(id="align", contract_id="nf-core/star/align@2.7.11b")])


def test_a_rename_bumps_once_and_cannot_replace_a_newer_one():
    service = _service()
    draft = drafts.create("draft", "ana")
    service.save(draft, name="first", expected_revision=0)
    with pytest.raises(ValueError, match="MI0201"):
        service.save(draft, name="stale", expected_revision=0)
    assert (drafts.read(draft).revision, drafts.read(draft).name) == (1, "first")


def test_two_internal_writes_in_an_action_stamp_the_revision_once():
    service = _service()
    draft = drafts.create("draft", "ana")
    build, _ = blueprint.resolve(GOALS["alignments only"])
    with transaction(), session_scope() as db:
        row = service.lock(db, draft)
        service.touch(db, row)
        service.project(db, row, _graph(), build=build)
    assert drafts.read(draft).revision == 1


def test_the_same_name_again_is_a_noop():
    service = _service()
    draft = drafts.create("draft", "ana")
    service.save(draft, name="draft", expected_revision=0)
    assert drafts.read(draft).revision == 0


def test_http_save_requires_a_revision_and_returns_conflict_for_a_stale_tab():
    from fastapi.testclient import TestClient
    from mendel_agent.main import create_app

    client = TestClient(create_app())
    made = client.post("/api/pipeline/drafts", json={}).json()
    url = f"/api/pipeline/drafts/{made['id']}"
    assert made["revision"] == 0
    assert client.put(url, json={"name": "x"}).status_code == 422
    saved = client.put(url, json={"name": "x", "expected_revision": 0})
    assert saved.status_code == 200 and saved.json()["revision"] == 1
    stale = client.put(url, json={"name": "y", "expected_revision": 0})
    assert stale.status_code == 409 and "MI0201" in stale.json()["detail"]
