"""A run's report: the pipeline report built from the artifact the run used, with how it went."""

import json
from pathlib import Path

FAILING = Path(__file__).parents[3] / "tests/fixtures/weblog/failing-run.jsonl"
PIPELINE = Path(__file__).parents[3] / "tests/fixtures/pipeline-v11/pipeline.yml"


def _bundle() -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("pipeline.yml", PIPELINE.read_text())
        archive.writestr("main.nf", "workflow {}\n")
        archive.writestr("nextflow.config", "params {\n    input = null\n}\n")
    return buffer.getvalue()


def test_a_run_with_a_readable_pipeline_has_a_report(client):
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", _bundle())},
                           data={"name": "RNA-seq counts"}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "x"}}).json()["run_id"]
    answer = client.get(f"/api/runs/{run_id}/report")
    assert answer.status_code == 200, answer.text
    assert answer.headers["content-type"].startswith("text/html")
    assert "How the run went" in answer.text and "Our choices" in answer.text
    markdown = client.get(f"/api/runs/{run_id}/report", params={"format": "md"})
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert "## How the run went" in markdown.text


def test_a_run_whose_pipeline_cannot_be_read_has_no_report(client, ingest_client, a_run):
    for line in FAILING.read_text().splitlines():
        if line.strip():
            ingest_client.post(f"/events/{a_run.id}/{a_run.ingest_secret}", json=json.loads(line))
    assert client.get(f"/api/runs/{a_run.id}/report").status_code == 404


def test_an_unknown_run_has_no_report(client):
    assert client.get("/api/runs/nope/report").status_code == 404
