"""The default view's endpoint, and `/graph`, when the artifact is gone (A192, #613)."""

import json
from pathlib import Path

FIXTURE = Path(__file__).parents[3] / "tests/fixtures/weblog/failing-run.jsonl"


def _ingest(ingest_client, a_run):
    for line in FIXTURE.read_text().splitlines():
        if line.strip():
            ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}",
                               json=json.loads(line))


def test_an_unreadable_artifact_still_answers(client, ingest_client, a_run):
    """A192. The counts are folded from events and are worth showing. A 404 on the DEFAULT
    view turns a readable run into a blank page."""
    _ingest(ingest_client, a_run)

    answer = client.get(f"/api/runs/{a_run.id}/overview")
    assert answer.status_code == 200
    body = answer.json()
    assert body["steps_declared"] == 0
    assert body["rows"] and all(row["declared"] is False for row in body["rows"])


def test_a_run_whose_artifact_is_gone_is_drawn_from_its_tasks(client, ingest_client, a_run):
    """#613, the operator's choice (2026-12-03): not a 404, which drew a finished run's steps as
    *did not run*. One node per process the run recorded, in the order they started, with its
    counts, **marked inferred**; no wires, because nothing recorded says how they connect."""
    _ingest(ingest_client, a_run)
    overview = client.get(f"/api/runs/{a_run.id}/overview").json()
    assert overview["steps_declared"] == 0, "the premise: this run's artifact cannot be read"

    answer = client.get(f"/api/runs/{a_run.id}/graph")
    assert answer.status_code == 200
    body = answer.json()
    assert body["inferred"] is True
    assert body["wires"] == []
    processes = {row["process"] for row in overview["rows"]}
    assert body["nodes"] and {node["process"] for node in body["nodes"]} == processes
    for node in body["nodes"]:
        row = next(r for r in overview["rows"] if r["process"] == node["process"])
        assert (node["done"], node["failed"], node["total"]) == (row["done"], row["failed"],
                                                                 row["tasks"])
    assert len({node["id"] for node in body["nodes"]}) == len(body["nodes"])


def _spine_bundle() -> bytes:
    """The real emitted spine, zipped — the overview needs an artifact it can read."""
    import io
    import zipfile

    spine = Path(__file__).parents[3] / "tests/fixtures/pipeline/rnaseq-spine.yml"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("pipeline.yml", spine.read_text())
        archive.writestr("main.nf", "workflow {}\n")
        archive.writestr("nextflow.config", "params {\n    input = null\n}\n")
    return buffer.getvalue()


def test_every_declared_step_is_a_row_before_the_run_starts(client):
    """The front door's shape is known at submission. A run that has done nothing still
    answers with its whole pipeline, which is where the reader learns what it will do."""
    artifact = client.post("/api/artifacts",
                           files={"bundle": ("p.zip", _spine_bundle())}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "x"}}).json()["run_id"]

    body = client.get(f"/api/runs/{run_id}/overview").json()
    assert body["steps_declared"] == 5 and body["steps_finished"] == 0
    assert len(body["rows"]) == 5
    assert all(row["declared"] and not row["reached"] for row in body["rows"])
    assert all(row["memory_peak_bytes"] is None for row in body["rows"]), "absent, not zero"
    assert client.get(f"/api/runs/{run_id}/graph").json()["inferred"] is False


def test_an_unknown_run_has_no_overview(client):
    assert client.get("/api/runs/nope/overview").status_code == 404


def test_the_polled_run_views_do_not_replay_the_record(client, ingest_client, session, monkeypatch):
    """#565. `/runs/{id}`, `/graph` and `/overview` are polled every 4 s while a run is live,
    and each replayed every event the run produced: O(events × tasks) per poll. They read the
    projection, which `test_the_projection_restores_the_folded_state_at_every_event` holds
    equal to the replay, so their answers must not change when the record cannot be read."""
    from wiener_api import repository
    from wiener_api.settings import settings

    artifact = client.post("/api/artifacts",
                           files={"bundle": ("p.zip", _spine_bundle())}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "x"}}).json()["run_id"]
    _ingest(ingest_client, repository.run(session, settings.lab_id, run_id))
    paths = [f"/api/runs/{run_id}", f"/api/runs/{run_id}/graph", f"/api/runs/{run_id}/overview"]
    replayed = [client.get(path) for path in paths]
    assert [r.status_code for r in replayed] == [200, 200, 200]
    assert replayed[0].json()["tasks"], "no task folded: this would compare nothing"

    def unreadable(*args, **kwargs):
        raise AssertionError("a polled view read the run's record")

    monkeypatch.setattr(repository, "events", unreadable)
    assert [client.get(path).json() for path in paths] == [r.json() for r in replayed]


def test_an_unchanged_run_answers_the_poll_with_not_modified(client, ingest_client, session):
    """#593. The run page asks for `/runs/{id}`, `/graph` and `/overview` every 4 s, and each
    restored the run and laid it out again though nothing had happened. Each says what its
    answer is a function of (an ETag); the same tag back is a 304, and an event changes it."""
    from wiener_api import repository
    from wiener_api.settings import settings

    artifact = client.post("/api/artifacts",
                           files={"bundle": ("p.zip", _spine_bundle())}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "x"}}).json()["run_id"]
    run = repository.run(session, settings.lab_id, run_id)
    lines = [line for line in FIXTURE.read_text().splitlines() if line.strip()]
    ingest_client.post(f"/events/{run.id}/{run.ingest_secret}", json=json.loads(lines[0]))
    for path in (f"/api/runs/{run_id}", f"/api/runs/{run_id}/graph",
                 f"/api/runs/{run_id}/overview"):
        first = client.get(path)
        tag = first.headers["etag"]
        assert first.status_code == 200 and tag
        again = client.get(path, headers={"If-None-Match": tag})
        assert again.status_code == 304 and again.content == b""
    ingest_client.post(f"/events/{run.id}/{run.ingest_secret}", json=json.loads(lines[1]))
    moved = client.get(f"/api/runs/{run_id}/overview", headers={"If-None-Match": tag})
    assert moved.status_code == 200 and moved.headers["etag"] != tag
