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
                      "forge_proposal_sample",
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


@pytest.mark.parametrize("piece", ["tool_measurer", "nonsense"])
def test_opening_an_unregistered_kind_is_refused(client, piece):
    """A kind the forge does not draft yet is refused with its code: never a server error, never
    a tool import instead."""
    refused = client.post(BASE, json={"kind": "import", "path": "star/align", "piece": piece})
    assert refused.status_code == 422 and "MF0538" in refused.text


BED = {"id": "bed", "version": "0.1.0", "reads": ["regions.bed"], "extensions": [".bed"],
       "record": "contig"}


def test_a_format_opens_from_its_spec_with_its_slots_waiting(client):
    opened = client.post(BASE, json={"kind": "import", "piece": "format", "id": "bed",
                                     "spec": BED})
    assert opened.status_code == 201, opened.text
    [piece] = opened.json()["pieces"]
    assert (piece["kind"], piece["id"]) == ("format", "bed")
    items = {i["key"]: i for i in piece["items"]}
    assert items["declaration"]["status"] == "approved"
    code = items["code:bed.py"]
    assert code["status"] == "proposed" and "TODO(1)" in code["value"]


def test_a_registry_format_opens_again_from_its_files(client):
    opened = client.post(BASE, json={"kind": "recreate", "piece": "format", "id": "fasta"})
    assert opened.status_code == 201, opened.text
    items = {i["key"]: i for i in opened.json()["pieces"][0]["items"]}
    assert items["code:fasta.py"]["value"] == items["code:fasta.py"]["registry"]


def test_a_new_piece_the_registry_holds_is_refused(client):
    spec = {**BED, "id": "fasta", "reads": ["fasta.contigs"], "extensions": [".fa"]}
    refused = client.post(BASE, json={"kind": "import", "piece": "format", "id": "fasta",
                                      "spec": spec})
    assert refused.status_code == 422 and "MF0506" in refused.text


def test_a_piece_opens_from_its_files_written_by_the_person(client):
    items = {"declaration": "declares: format\nid: bed\nversion: 0.1.0\nreads: [regions.bed]\n"
                            "extensions: [.bed]\nrecord: contig\nentry: piece/bed.py\n",
             "code:bed.py": "def confirms(first):\n    return True\n"}
    opened = client.post(BASE, json={"kind": "import", "piece": "format", "id": "bed",
                                     "items": items})
    assert opened.status_code == 201, opened.text
    found = {i["key"]: i for i in opened.json()["pieces"][0]["items"]}
    assert {i["status"] for i in found.values()} == {"approved"}
    assert found["code:bed.py"]["revisions"][0]["actor"] == "person"


@pytest.mark.parametrize("body", [
    {"kind": "recreate", "piece": "format", "id": "../../x"},
    {"kind": "import", "piece": "format", "id": "../x", "items": {"code:x.py": "pass\n"}},
    {"kind": "import", "piece": "codec", "id": "a/b", "spec": {"version": "0.1.0",
                                                               "extensions": [".z"]}}])
def test_a_piece_id_that_leaves_its_folder_is_refused(client, body):
    """Final review (slice 3): an id is a folder name, never a path."""
    refused = client.post(BASE, json=body)
    assert refused.status_code == 422 and "MF0538" in refused.text


def test_an_mcp_clients_spec_is_proposed_as_the_ais_not_decided(client):
    """Final review (slice 3): a declaration from MCP waits for a person, as the AI's."""
    from mendel_api.agent import mcp
    from mendel_api.services.forge import store

    opened = mcp.open_proposal(kind="import", piece="format", id="bed",
                               spec={k: v for k, v in BED.items() if k != "id"})
    item = store.load(opened["proposal_id"]).drafts["format:bed"].items["declaration"]
    assert (item.status.value, item.current.actor.value) == ("proposed", "ai")


# --- Samples (forge plan for #524, slice 4) ----------------------------------------------------

def _bed(client) -> str:
    opened = client.post(BASE, json={"kind": "import", "piece": "format", "id": "bed",
                                     "spec": BED})
    assert opened.status_code == 201, opened.text
    return opened.json()["id"]


def test_a_public_sample_is_fetched_kept_and_listed(client, monkeypatch):
    from mendel_api.services.forge import samples

    fetched = []
    monkeypatch.setattr(samples, "_download",
                        lambda url: fetched.append(url) or b"chr1\t0\t10\n")
    monkeypatch.setattr(samples, "_public_host", lambda host: None)
    proposal_id = _bed(client)
    added = client.post(f"{BASE}/{proposal_id}/samples", json={
        "url": "https://raw.githubusercontent.com/nf-core/test-datasets/x/a.bed"})
    assert added.status_code == 201, added.text
    [sample] = client.get(f"{BASE}/{proposal_id}/samples").json()
    assert (sample["origin"], sample["name"], sample["case"]) == ("public", "a.bed", "a")
    assert fetched and client.post(f"{BASE}/{proposal_id}/samples", json={
        "url": "http://plain.example/a.bed"}).status_code == 422


def test_a_persons_file_is_read_in_place_and_listed_by_fingerprint(client, tmp_path, monkeypatch):
    from mendel_api.settings import settings

    data = tmp_path / "data"
    data.mkdir()
    own = data / "patient_17.bed"
    own.write_bytes(b"chr2\t0\t5\n")
    monkeypatch.setattr(settings, "data_roots", [data])
    proposal_id = _bed(client)
    before = sorted(p for p in settings.forge_cache.rglob("*") if p.is_file())
    added = client.post(f"{BASE}/{proposal_id}/samples", json={"path": str(own), "own": True})
    assert added.status_code == 201, added.text
    after = sorted(p for p in settings.forge_cache.rglob("*") if p.is_file())
    assert before == after, "a person's file is never copied"
    [sample] = client.get(f"{BASE}/{proposal_id}/samples").json()
    assert sample["origin"] == "person" and len(sample["digest"]) == 64
    assert "patient_17" not in str(sample) and str(data) not in str(sample)


def test_a_persons_path_outside_the_data_roots_is_refused(client, tmp_path, monkeypatch):
    from mendel_api.settings import settings

    monkeypatch.setattr(settings, "data_roots", [tmp_path / "data"])
    (tmp_path / "data").mkdir()
    outside = tmp_path / "elsewhere.bed"
    outside.write_bytes(b"x")
    proposal_id = _bed(client)
    refused = client.post(f"{BASE}/{proposal_id}/samples", json={"path": str(outside),
                                                                 "own": True})
    assert refused.status_code == 422 and "MF0542" in refused.text


@pytest.mark.parametrize("url", ["https://127.0.0.1/a.tsv", "https://localhost/a.tsv",
                                 "https://169.254.169.254/latest/meta-data",
                                 "https://10.0.0.5/a.tsv"])
def test_a_public_sample_never_comes_from_an_internal_address(client, url, monkeypatch):
    """Final review (slice 4): the server fetches only from public hosts, checked before any
    connection (the download itself is stubbed: only the address check can refuse)."""
    from mendel_api.services.forge import samples

    monkeypatch.setattr(samples, "_download", lambda url: b"x\n")
    proposal_id = _bed(client)
    refused = client.post(f"{BASE}/{proposal_id}/samples", json={"url": url})
    assert refused.status_code == 422 and "MF0542" in refused.text
