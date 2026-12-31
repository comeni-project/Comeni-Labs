"""What sent a run, one key per kind (keys and one source, spec 2026-12-31, decision 1)."""

import pytest
import wiener_rows
from wiener_api import repository
from wiener_api.models import RunArtifact
from wiener_api.settings import settings


def _upload(client, a_bundle, **form):
    return client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}, data=form)


def _stored(session, artifact_id) -> RunArtifact:
    session.expire_all()
    return repository.artifact(session, settings.lab_id, artifact_id)


def test_an_analysis_upload_records_the_analysis(client, a_bundle, session):
    answer = _upload(client, a_bundle, sent_by="analysis", analysis="draft-1")
    stored = _stored(session, answer.json()["artifact_id"])
    assert (stored.sent_by, stored.analysis, stored.test) == ("analysis", "draft-1", None)


def test_a_registry_test_upload_records_its_test(client, a_bundle, session):
    answer = _upload(client, a_bundle, sent_by="registry", test="fingerprint-1")
    stored = _stored(session, answer.json()["artifact_id"])
    assert (stored.sent_by, stored.analysis, stored.test) == ("registry", None, "fingerprint-1")


@pytest.mark.parametrize("form", [{}, {"sent_by": "forge"}])
def test_a_hand_or_forge_upload_names_no_analysis(client, a_bundle, session, form):
    answer = _upload(client, a_bundle, **form)
    stored = _stored(session, answer.json()["artifact_id"])
    assert (stored.sent_by, stored.analysis) == (form.get("sent_by", "hand"), None)


@pytest.mark.parametrize("form", [
    {"sent_by": "analysis"},                                 # an analysis with no id
    {"sent_by": "analysis", "analysis": ""},                 # an empty id is no id
    {"sent_by": "registry"},                                 # a test with no fingerprint
    {"sent_by": "hand", "analysis": "draft-1"},              # an id that says it is not one
    {"sent_by": "analysis", "analysis": "d", "test": "t"},   # two senders at once
])
def test_an_upload_that_says_two_things_or_half_of_one_is_refused(client, a_bundle, form):
    assert _upload(client, a_bundle, **form).status_code == 422


def _run_of(session, analysis: str | None, minutes: int, **artifact):
    from datetime import UTC, datetime, timedelta

    art = wiener_rows.an_artifact(session)
    row = repository.artifact(session, settings.lab_id, art)
    row.sent_by, row.analysis = ("analysis", analysis) if analysis else ("hand", None)
    for key, value in artifact.items():
        setattr(row, key, value)
    session.commit()
    return wiener_rows.a_run(session, artifact_id=art,
                             submitted_at=datetime.now(UTC) - timedelta(minutes=minutes))


def test_an_analysis_s_runs_are_asked_of_the_server_all_of_them(client, session):
    mine = [_run_of(session, "a", m) for m in range(30)]
    _run_of(session, "b", 1)
    _run_of(session, None, 2)
    page = client.get("/api/runs", params={"analysis": "a"}).json()
    assert {r["id"] for r in page["runs"]} == {r.id for r in mine} and page["total"] == 30


def test_each_analysis_s_latest_run_in_one_call(client, session):
    _run_of(session, "a", 9)
    newest_a = _run_of(session, "a", 1)
    only_b = _run_of(session, "b", 5)
    latest = client.get("/api/runs/latest", params={"analyses": "a,b,c"}).json()["latest"]
    assert {k: v["id"] for k, v in latest.items()} == {"a": newest_a.id, "b": only_b.id}


def test_a_run_s_own_page_says_what_sent_it(client, session):
    run = _run_of(session, "draft-9", 3)
    state = client.get(f"/api/runs/{run.id}").json()
    assert (state["sent_by"], state["analysis"]) == ("analysis", "draft-9")
