"""Places to run as a table (keys and one source, decision 2): a fixed name, a label to rename,
a soft delete, and the database holding every run to a place that exists."""

import pytest
import wiener_rows
from cryptography.fernet import Fernet
from wiener_api import repository
from wiener_api.settings import settings

AWS = {"name": "lab-aws", "label": "Lab AWS", "kind": "awsbatch", "region": "eu-west-1",
       "queue": "comeni-queue", "bucket": "lab-bucket", "prefix": "comeni",
       "cli_path": "/home/ec2-user/miniconda/bin/aws", "access_key_id": "AKIAIOSFODNN7EXAMPLE",
       "secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"}


@pytest.fixture(autouse=True)
def sealing(monkeypatch):
    monkeypatch.setenv("COMENI_SETTINGS_KEY", Fernet.generate_key().decode())


def _save(client, places):
    return client.put("/api/wiener/settings/running.runners", json={"value": places})


def _place(session, name):
    session.expire_all()
    return repository.runner(session, settings.lab_id, name)


def test_a_saved_place_is_a_row_with_its_key_sealed(client, session):
    assert _save(client, [AWS]).status_code == 200
    row = _place(session, "lab-aws")
    assert (row.record["kind"], row.record["label"]) == ("awsbatch", "Lab AWS")
    assert row.removed_at is None
    assert AWS["secret_access_key"] not in str(row.record), "the key is stored sealed"
    listed = client.get("/api/wiener/runners").json()["runners"]
    assert [r["name"] for r in listed] == ["local", "lab-aws"]


def test_a_new_label_keeps_the_place_s_key(client, session):
    _save(client, [AWS])
    relabelled = {**AWS, "label": "AWS, the lab's", "secret_access_key": None}
    assert _save(client, [relabelled]).status_code == 200
    assert _place(session, "lab-aws").record["label"] == "AWS, the lab's"
    from wiener_api import runners

    assert "lab-aws" in runners.of_installation().runners, "its key was kept, so it still builds"


def test_a_removed_place_keeps_its_row_so_its_runs_keep_their_place(client, session):
    _save(client, [AWS])
    wiener_rows.a_run(session, runner="lab-aws", executor="awsbatch", phase="succeeded")
    assert _save(client, []).status_code == 200
    assert _place(session, "lab-aws").removed_at is not None
    page = client.get("/api/wiener/runners").json()
    assert [r["name"] for r in page["runners"]] == ["local"], "a removed place is never offered"
    assert [(r["name"], r["label"]) for r in page["removed"]] == [("lab-aws", "Lab AWS")]


def test_a_removed_place_takes_no_run(client, session, a_bundle):
    _save(client, [AWS])
    _save(client, [])
    art = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()["artifact_id"]
    answer = client.post("/api/runs", json={"artifact_id": art, "params": {}, "runner": "lab-aws"})
    assert answer.status_code == 422 and "MW0104" in answer.text


def test_this_computer_s_runs_at_once_live_in_its_row(client, session):
    answer = client.put("/api/wiener/settings/running.at_once_here", json={"value": "2"})
    assert answer.status_code == 200
    assert _place(session, "local").record["at_once"] == 2
    from wiener_api import worker

    assert worker.places_at_once()("local") == 2
    menu = client.get("/api/wiener/settings").json()
    shown = {e["setting"]["key"]: e["shown"] for s in menu["sections"] for e in s["entries"]}
    assert shown["running.at_once_here"]["value"] == "2"
