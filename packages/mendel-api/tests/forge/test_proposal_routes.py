"""Proposals over HTTP (forge plan, slice 2a): listed, opened, read, decided, assembled, closed."""

import shutil

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from mendel_api import jobs
from mendel_api.db import session_scope
from mendel_api.main import create_app
from mendel_api.services import catalogue
from mendel_api.settings import settings
from mendel_api_tests.catalogue import FakeSource
from mendel_api_tests.database import reachable
from support.paths import REGISTRY

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

BASE = "/api/forge/proposals"


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    with session_scope() as db:
        for table in ("forge_pull_request", "forge_test_run",
                      "forge_proposal_event", "forge_proposal_revision", "forge_proposal_item",
                      "forge_proposal_piece", "forge_proposal", "agent_event", "agent_turn",
                      "catalogue_module", "catalogue_sync"):
            db.execute(sa.text(f"DELETE FROM {table}"))
    cache = tmp_path / "forge"
    shutil.copytree(REGISTRY / "tools/nf-core/star/align/module",
                    cache / "nf-core-modules/modules/nf-core/star/align")
    monkeypatch.setattr(settings, "forge_cache", cache)
    catalogue.run_sync(FakeSource(["star/align", "bwa/mem"]))
    queued.clear()

    async def enqueue(name, *args, **kwargs):
        queued.append((name, args))
        return True

    monkeypatch.setattr(jobs, "enqueue", enqueue)
    monkeypatch.setattr(settings, "forge", True)
    return TestClient(create_app())


queued: list = []


def test_a_recreate_opens_lists_and_reads_with_the_registrys_values(client):
    opened = client.post(BASE, json={"kind": "recreate", "path": "star/align"})
    assert opened.status_code == 201, opened.text
    proposal = opened.json()
    [piece] = proposal["pieces"]
    assert (piece["kind"], piece["id"]) == ("tool", "star/align")
    assert piece["waiting"] == len(piece["items"]) > 0
    item = piece["items"][0]
    assert item["value"] == item["registry"] and item["revisions"][0]["actor"] == "registry"
    listed = client.get(BASE).json()["proposals"]
    assert [p["id"] for p in listed] == [proposal["id"]]
    assert client.get(f"{BASE}/{proposal['id']}").json()["id"] == proposal["id"]


def test_accept_unchanged_then_a_decision_by_hand(client):
    proposal = client.post(BASE, json={"kind": "recreate", "path": "star/align"}).json()
    accepted = client.post(f"{BASE}/{proposal['id']}/accept-unchanged")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["pieces"][0]["waiting"] == 0
    item = accepted.json()["pieces"][0]["items"][0]
    removed = client.post(f"{BASE}/{proposal['id']}/items", json={
        "ref": "tool:star/align", "item": item["key"], "move": "remove",
        "expected": item["revisions"][-1]["n"]})
    assert removed.status_code == 200, removed.text


def test_a_stale_decision_is_refused_with_its_code(client):
    proposal = client.post(BASE, json={"kind": "recreate", "path": "star/align"}).json()
    item = proposal["pieces"][0]["items"][0]
    answer = client.post(f"{BASE}/{proposal['id']}/items", json={
        "ref": "tool:star/align", "item": item["key"], "move": "approve", "expected": 9})
    assert answer.status_code == 422 and answer.json()["detail"].startswith("MF0506")


def test_an_import_has_no_upstream_diff_and_closes(client):
    proposal = client.post(BASE, json={"kind": "import", "path": "bwa/mem"}).json()
    assert client.get(f"{BASE}/{proposal['id']}/upstream").json() == []
    closed = client.post(f"{BASE}/{proposal['id']}/close", json={"why": "not now"})
    assert closed.json()["state"] == "closed"
    again = client.post(f"{BASE}/{proposal['id']}/close", json={"why": "twice"})
    assert again.status_code == 422 and again.json()["detail"].startswith("MF0535")


def test_an_unknown_proposal_is_404(client):
    assert client.get(f"{BASE}/nope").status_code == 404


def test_opening_starts_the_forges_drafting_turn(client):
    proposal = client.post(BASE, json={"kind": "import", "path": "bwa/mem"}).json()
    talk = client.get(f"{BASE}/{proposal['id']}/conversation").json()
    [said] = [e for e in talk["events"] if e["kind"] == "said"]
    assert said["text"].startswith("Draft this import of bwa/mem")
    assert queued and queued[-1][0] == "run_agent_turn"
    assert queued[-1][1] == (talk["conversation_id"], said["turn"] + 1)


def test_a_stack_started_with_the_forge_off_refuses_it(client, monkeypatch):
    """Forge plan, slice 4: off unless switched on. Its routes stay in the API's shape and
    refuse, coded, so nothing of it runs."""
    monkeypatch.setattr(settings, "forge", False)
    for answer in (client.get(BASE), client.post(BASE, json={"kind": "import", "path": "bwa/mem"})):
        assert answer.status_code == 409 and answer.json()["detail"].startswith("MF0537")


@pytest.mark.parametrize("piece", ["tool_measurer", "format"])
def test_opening_an_unregistered_kind_is_refused(client, piece):
    """A kind the forge does not draft yet, or does not draft as a proposal yet (a format until
    slice 3), is refused with its code: never a server error, never a tool import instead."""
    refused = client.post(BASE, json={"kind": "import", "path": "star/align", "piece": piece})
    assert refused.status_code == 422 and "MF0538" in refused.text
