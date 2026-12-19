"""A finished run's results as one zip: everything it published, and its report."""

import io
import zipfile

import pytest
import wiener_rows
from comeni_core.zipstream import CHECKSUMS
from wiener_api.services import launcher
from wiener_files import bundle as _bundle
from wiener_files import publish as _publish


@pytest.fixture
def finished(session):
    return wiener_rows.a_run(session, phase="succeeded")


def _held(answer) -> dict[str, bytes]:
    assert answer.status_code == 200, answer.text
    with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        return {name: archive.read(name) for name in archive.namelist()}


def test_it_holds_every_published_file_and_the_report(client, session):
    from wiener_api.models import Run

    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", _bundle())}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "x"}}).json()["run_id"]
    session.get(Run, run_id).phase = "succeeded"
    session.commit()
    _publish(run_id, {f"star_align/deep/f{n:03}.txt": str(n) for n in range(250)})
    answer = client.get(f"/api/runs/{run_id}/results.zip")
    held = _held(answer)
    assert set(held) == {f"results/star_align/deep/f{n:03}.txt" for n in range(250)} | {
        "report.html", CHECKSUMS}
    assert held["results/star_align/deep/f249.txt"] == b"249"
    assert b"How the run went" in held["report.html"]
    assert f"results-{run_id[:8]}.zip" in answer.headers["content-disposition"]


def test_a_link_out_of_the_results_is_left_out(client, finished, tmp_path):
    _publish(finished.id, {"fastqc/a.html": "x"})
    secret = tmp_path / "secret.txt"
    secret.write_text("not a result")
    (launcher.results_dir(finished.id) / "fastqc" / "b.html").symlink_to(secret)
    held = _held(client.get(f"/api/runs/{finished.id}/results.zip"))
    assert "results/fastqc/a.html" in held and "results/fastqc/b.html" not in held


def test_an_unreadable_pipeline_still_gives_results(client, finished):
    _publish(finished.id, {"fastqc/a.html": "x"})
    assert set(_held(client.get(f"/api/runs/{finished.id}/results.zip"))) == {
        "results/fastqc/a.html", CHECKSUMS}


def test_a_live_run_is_409(client, session):
    live = wiener_rows.a_run(session, phase="running")
    _publish(live.id, {"fastqc/a.html": "x"})
    answer = client.get(f"/api/runs/{live.id}/results.zip")
    assert answer.status_code == 409 and "not finished" in answer.json()["detail"]


def test_nothing_published_is_404(client, finished):
    assert client.get(f"/api/runs/{finished.id}/results.zip").status_code == 404
    launcher.results_dir(finished.id).mkdir(parents=True)
    assert client.get(f"/api/runs/{finished.id}/results.zip").status_code == 404


def test_another_labs_run_is_404(client, session):
    theirs = wiener_rows.a_run(session, "somebody-else", phase="succeeded")
    _publish(theirs.id, {"fastqc/a.html": "x"})
    assert client.get(f"/api/runs/{theirs.id}/results.zip").status_code == 404


def test_results_say_their_total_size(client, finished):
    _publish(finished.id, {f"fastqc/f{n}.txt": "x" * 10 for n in range(5)})
    body = client.get(f"/api/runs/{finished.id}/results?limit=2").json()
    assert len(body["files"]) == 2 and body["bytes"] == 50
