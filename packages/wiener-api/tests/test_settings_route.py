"""Wiener reports its own settings (spec §7)."""

from fastapi.testclient import TestClient
from wiener_api.main import create_app
from wiener_api.settings import settings


def test_running_is_reported_with_each_value(monkeypatch, session):
    monkeypatch.setattr(settings, "api_token", "")
    monkeypatch.setattr(settings, "otlp_endpoint", "")
    body = TestClient(create_app()).get("/api/wiener/settings").json()
    assert [s["key"] for s in body["sections"]] == ["retention_runs", "running"]
    running = next(s for s in body["sections"] if s["key"] == "running")
    rows = {e["setting"]["key"]: e["shown"] for e in running["entries"]}
    assert rows["running.runtime"]["value"] == settings.container_profile
    assert rows["running.token"]["value"].startswith("open")
    assert rows["running.telemetry"]["value"] == "off"
    # Reported from Wiener's own environment, so locked; the places to run (#618), the cloud
    # data sources (#516), when a quiet run is called lost, and how many runs this computer
    # starts at once (the run queue in Postgres) are what a person sets here.
    added = {"running.runners", "running.sources", "running.lost_after", "running.at_once_here"}
    assert rows["running.lost_after"]["value"] == "30"
    assert all(shown["locked"] for key, shown in rows.items() if key not in added)
    assert not any(rows[key]["locked"] for key in added)


def test_the_token_is_never_served(monkeypatch, session):
    monkeypatch.setattr(settings, "api_token", "wiener-secret-token-5678")
    client = TestClient(create_app())
    answer = client.get(
        "/api/wiener/settings", headers={"Authorization": "Bearer wiener-secret-token-5678"}
    )
    assert answer.status_code == 200
    assert "wiener-secret-token-5678" not in answer.text
    assert client.get("/api/wiener/settings").status_code == 401


def _entries(client) -> dict:
    menu = client.get("/api/wiener/settings").json()
    return {e["setting"]["key"]: e for s in menu["sections"] for e in s["entries"]}


def test_a_retention_limit_is_written_and_read_back(client):
    """Part H: the operator wanted every limit on the menu, Wiener's included, and changeable."""
    answer = client.put("/api/wiener/settings/retention_runs.work_failed_days",
                        json={"value": "30"})
    assert answer.status_code == 200
    shown = _entries(client)["retention_runs.work_failed_days"]["shown"]
    assert shown["value"] == "30" and shown["locked"] is False
    client.put("/api/wiener/settings/retention_runs.work_failed_days", json={"value": "90"})
    assert _entries(client)["retention_runs.work_failed_days"]["shown"]["value"] == "90"


def test_running_stays_read_only(client):
    answer = client.put("/api/wiener/settings/running.runtime", json={"value": "x"})
    assert answer.status_code == 409


def test_a_value_the_limit_cannot_hold_is_refused(client):
    answer = client.put("/api/wiener/settings/retention_runs.runs_days", json={"value": "12"})
    assert answer.status_code == 422


def test_an_env_variable_pins_a_retention_limit(client, monkeypatch):
    monkeypatch.setenv("WIENER_RETENTION_WORK_FAILED_DAYS", "1")
    shown = _entries(client)["retention_runs.work_failed_days"]["shown"]
    assert shown["value"] == "1" and shown["locked"] and shown["reason"]["kind"] == "pinned"


def test_a_place_with_runs_waiting_or_going_cannot_be_removed(client, session):
    """The run queue in Postgres, goal 6: a run left on a place that no longer exists waits for
    ever (the 7 December AWS walk). Removing the place is refused and names what is on it."""
    from datetime import UTC, datetime

    import wiener_rows
    from wiener_api.models import Runner

    session.add(Runner(lab_id=settings.lab_id, name="lab-hpc",
                       record={"name": "lab-hpc", "kind": "ssh"},
                       updated_at=datetime.now(UTC), updated_by="test"))
    session.commit()
    waiting = wiener_rows.a_run(session, runner="lab-hpc", executor="ssh", phase="queued")
    answer = client.put("/api/wiener/settings/running.runners", json={"value": []})
    assert answer.status_code == 422
    assert "lab-hpc" in answer.json()["detail"] and "1 run" in answer.json()["detail"]
    waiting.phase = "cancelled"
    session.commit()
    assert client.put("/api/wiener/settings/running.runners", json={"value": []}).status_code == 200
