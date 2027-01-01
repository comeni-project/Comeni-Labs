"""Upload, submit, read. The public surface — `docs/design/wiener.md` §13."""

import io
import os
import zipfile


def test_an_uploaded_artifact_is_content_addressed(client, a_bundle):
    response = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)})
    assert response.status_code == 201
    assert len(response.json()["digest"]) == 71  # "sha256:" + 64


def test_the_digest_is_over_the_tree_and_not_over_the_zip(client, a_bundle):
    """Two archives of the same files, built differently, must agree — the whole reason the
    digest walks sorted (path, sha256) pairs rather than hashing the upload."""
    other = io.BytesIO()
    with zipfile.ZipFile(other, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("nextflow.config", "params {\n    input = null\n    fasta = null\n}\n")
        archive.writestr("main.nf", "workflow {}\n")

    first = client.post("/api/artifacts", files={"bundle": ("a.zip", a_bundle)}).json()
    second = client.post("/api/artifacts", files={"bundle": ("b.zip", other.getvalue())}).json()
    assert first["digest"] == second["digest"]
    assert first["artifact_id"] != second["artifact_id"]


def test_an_archive_that_escapes_its_directory_is_refused(client):
    """The upload is authenticated by nothing in W1 (§12.1), so a member named `../` is
    checked here rather than trusted to whoever posts it."""
    hostile = io.BytesIO()
    with zipfile.ZipFile(hostile, "w") as archive:
        archive.writestr("../escaped.txt", "no")
    assert client.post(
        "/api/artifacts", files={"bundle": ("evil.zip", hostile.getvalue())}
    ).status_code == 422


def test_submitting_a_run_returns_an_opaque_id_and_queues_it_in_its_row(client, a_bundle):
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    # Local paths: a cloud URI is accepted only inside a configured source now (#516), and this
    # test is about the id and the queue, not about where inputs come from.
    params = {"input": "/lab/sheet.csv", "fasta": "/refs/GRCh38.fa"}
    response = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                              "params": params, "executor": "local"})
    assert response.status_code == 202 and len(response.json()["run_id"]) == 32
    assert client.queued == [], "the run's row is its place in the queue, not a Redis job"


def test_a_key_the_artifact_never_declared_is_refused(client, a_bundle):
    """**The artifact is the schema.** Mendel emits `= null` for every value only the lab can
    supply, so a submission fills precisely those — and a typo, or a parameter this pipeline
    does not have, is refused rather than silently ignored by Nextflow."""
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    response = client.post("/api/runs", json={
        "artifact_id": artifact["artifact_id"],
        "params": {"input": "x", "fasta": "y", "gtf": "z"},   # this artifact has no gtf hole
    })
    assert response.status_code == 422
    assert response.json()["detail"]["unknown"] == ["gtf"]


def test_a_hole_left_unfilled_is_refused(client, a_bundle):
    """The other direction. Nextflow would fail deep inside the run with `Missing fromPath
    parameter`; refusing at submit says which parameter, before anything is launched."""
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    response = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                              "params": {"input": "x"}})
    assert response.status_code == 422
    assert response.json()["detail"] == {
        "message": "MW0102: a run fills exactly the parameters the artifact leaves null",
        "declared": ["fasta", "input"], "unknown": [], "missing": ["fasta"],
    }


def test_the_params_reach_a_params_file_and_the_argv(client, a_bundle, session, tmp_path,
                                                     monkeypatch):
    """End of the path: submit -> the run's params.json -> launch -> `-params-file`.

    A **list** value survives, which a `--input` splice could not carry — the emitted spine
    reads `params.input instanceof List`, so this is not hypothetical.
    """
    import json

    from wiener_api import repository
    from wiener_api.services import launcher
    from wiener_api.settings import settings

    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    params = {"input": ["r1.fastq.gz", "r2.fastq.gz"], "fasta": "/refs/GRCh38.fa"}
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": params}).json()["run_id"]
    assert client.queued == []

    # The launcher records what it spawned (Plan 6 phase 1), so a stand-in for a process
    # has to look like one. `os.getpid()` because the pid is verified against `/proc`.
    monkeypatch.setattr(launcher, "_spawn",
                        lambda argv, cwd, env=None: type("P", (), {"pid": os.getpid()})())
    launcher.launch(run_id)

    workdir = launcher.work_dir(run_id)
    assert json.loads((workdir / "params.json").read_text()) == params
    run = repository.run(session, settings.lab_id, run_id)
    argv = launcher.command(run, workdir=str(workdir), has_params=True)
    assert argv[argv.index("-params-file") + 1] == f"{workdir}/params.json"


def test_no_route_accepts_a_server_path(client, a_bundle):
    """§12: Wiener chooses where things live. A client naming a directory is the defect Plan
    3A phase 6 deleted a whole transport over."""
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    assert client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                          "params": {"input": "x", "fasta": "y"},
                                          "work_dir": "/etc"}).status_code == 422


def test_submitting_an_unknown_artifact_is_refused(client):
    assert client.post("/api/runs", json={"artifact_id": "0" * 32,
                                          "params": {}}).status_code == 404


def test_an_executor_nothing_has_run_on_is_refused(client, a_bundle):
    """`Literal["local"]` until W5 — an enum offering `awsbatch` before anything has run there
    is a lie the API tells its own generated client, which would put it in a dropdown."""
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    assert client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                          "params": {"input": "x", "fasta": "y"},
                                          "executor": "awsbatch"}).status_code == 422


def test_the_board_lists_runs_newest_first(client, a_bundle):
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    ids = [client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                          "params": {"input": "x", "fasta": "y"}}).json()["run_id"]
           for _ in range(3)]
    # `/api/runs` is a PAGE now — `{runs, total}` — because the board filters and pages.
    page = client.get("/api/runs").json()
    assert [row["id"] for row in page["runs"]] == list(reversed(ids))
    assert page["total"] == len(ids)


def _spine_bundle() -> bytes:
    """The real emitted spine, zipped — the graph route needs an artifact it can read."""
    import io
    import zipfile
    from pathlib import Path

    spine = Path(__file__).parents[3] / "tests/fixtures/pipeline/rnaseq-spine.yml"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("pipeline.yml", spine.read_text())
        archive.writestr("main.nf", "workflow {}\n")
        archive.writestr("nextflow.config", "params {\n    input = null\n}\n")
    return buffer.getvalue()


def test_the_graph_is_the_pipelines_own_layout(client, session):
    """§9.1: nothing new is computed. Five steps in, five placed nodes out, and a producer
    above its consumer — the same arithmetic the builder's canvas draws."""
    artifact = client.post("/api/artifacts",
                           files={"bundle": ("p.zip", _spine_bundle())}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "x"}}).json()["run_id"]

    graph = client.get(f"/api/runs/{run_id}/graph").json()
    assert len(graph["nodes"]) == 5 and graph["wires"]
    by_id = {node["id"]: node for node in graph["nodes"]}
    # **Left to right, since Plan 4 phase 6.** `dag-core` is one implementation for both
    # canvases — `impl-reuse`: *both canvases, one arithmetic* — so flipping the builder's
    # orientation turned this graph with it. That is the intended consequence rather than a side
    # effect somebody has to discover.
    assert by_id["trimgalore"]["x"] < by_id["star_align"]["x"] < by_id["samtools_sort"]["x"]
    assert graph["width"] > 0 and graph["height"] > 0
    # Each node names its step's tool, so Home can say it as the canvas does (usability part 7).
    assert by_id["star_align"]["contract_id"].startswith("nf-core/star/align@")


def test_a_graph_for_a_run_that_has_done_nothing_still_draws_every_step(client):
    """A run that failed early still has a whole pipeline, and the steps that never started are
    what tell you where it stopped."""
    artifact = client.post("/api/artifacts",
                           files={"bundle": ("p.zip", _spine_bundle())}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "x"}}).json()["run_id"]

    graph = client.get(f"/api/runs/{run_id}/graph").json()
    assert all(node["total"] == 0 for node in graph["nodes"])
    assert not any(wire["active"] for wire in graph["wires"]), "nothing is running"


def test_the_graph_carries_no_lab_string(client):
    """§8's rule is about span attributes and the reason behind it is not: `script`, `workdir`
    and `tag` are the fields a laboratory's own words reach, and a graph is a screenshot people
    paste into tickets."""
    artifact = client.post("/api/artifacts",
                           files={"bundle": ("p.zip", _spine_bundle())}).json()
    run_id = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                            "params": {"input": "/data/PT-4471/sheet.csv"}}
                         ).json()["run_id"]

    body = client.get(f"/api/runs/{run_id}/graph").text
    assert "PT-4471" not in body and ".csv" not in body


def test_an_unknown_run_has_no_graph(client):
    assert client.get("/api/runs/nope/graph").status_code == 404


# --- the join key, which was a declared column with no assignment until 2026-08-30 -------


def test_an_uploaded_artifact_records_what_it_runs(client, a_real_bundle, session):
    """What lets a page put runs beside pipelines. Mendel reports the same for what it saved,
    worked out from the same bytes, so **neither server learns the other's identifiers**."""
    from comeni_core.artifact.bundle import Bundle
    from wiener_api.models import RunArtifact
    from wiener_api.settings import settings

    stored = client.post("/api/artifacts", files={"bundle": ("p.zip", a_real_bundle)}).json()
    row = session.get(RunArtifact, stored["artifact_id"])
    held = Bundle.in_directory(settings.artifact_root / stored["artifact_id"])
    assert row.run_identity == held.identity and held.files


def test_the_board_hands_back_the_join_key(client, a_run, a_real_bundle, session):
    """One statement for the page, like the task tallies — never a lookup per row."""
    stored = client.post("/api/artifacts", files={"bundle": ("p.zip", a_real_bundle)}).json()
    a_run.artifact_id = stored["artifact_id"]
    session.commit()

    row = next(r for r in client.get("/api/runs").json()["runs"] if r["id"] == a_run.id)
    assert row["run_identity"], "the board cannot join a run to its pipeline"
    assert row["run_identity"].startswith("run:sha256:")


def test_an_unknown_phase_or_status_is_a_422_naming_the_vocabulary(client, a_run):
    """Issue 274's CHECKs made the columns `Enum`s, which refuse an unknown value even in a
    WHERE: `?phase=done` was a 500. A closed filter takes its enum, so FastAPI answers 422 and
    lists what is allowed, as Mendel's closed filters do."""
    board = client.get("/api/runs", params={"phase": "done"})
    assert board.status_code == 422, board.text
    assert "succeeded" in board.text
    tasks = client.get(f"/api/runs/{a_run.id}/tasks", params={"status": "failed"})
    assert tasks.status_code == 422, tasks.text
    assert "FAILED" in tasks.text


def test_an_empty_value_for_a_required_hole_is_refused(client, a_bundle):
    """Second review I4 (#460): `""` means "run without it" only for an optional input; for a
    required one it would fail deep inside Nextflow."""
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    response = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                              "params": {"input": "x", "fasta": "  "}})
    assert response.status_code == 422
    assert response.json()["detail"]["empty"] == ["fasta"]


def test_an_optional_hole_may_be_left_empty(client, a_bundle, monkeypatch):
    from wiener_api.services import artifacts

    monkeypatch.setattr(artifacts, "optional_holes", lambda artifact_id: {"fasta"})
    artifact = client.post("/api/artifacts", files={"bundle": ("p.zip", a_bundle)}).json()
    response = client.post("/api/runs", json={"artifact_id": artifact["artifact_id"],
                                              "params": {"input": "x", "fasta": ""}})
    assert response.status_code == 202


# ── a pipeline that cannot be read is refused at upload (audit 5) ────────────────────────


def _bundle_with(document: str) -> bytes:
    other = io.BytesIO()
    with zipfile.ZipFile(other, "w") as archive:
        archive.writestr("main.nf", "workflow {}\n")
        archive.writestr("pipeline.yml", document)
    return other.getvalue()


def _real(**changes) -> str:
    import yaml
    from comeni_core.artifact.pipeline import Pipeline
    from comeni_core.goal.asked import Goal

    data = Pipeline(intent=Goal().intent, facts=Goal().facts).model_dump(mode="json")
    return yaml.safe_dump({**data, **changes}, sort_keys=False)


def test_a_bundle_from_a_newer_schema_is_refused(client):
    from comeni_core.artifact.pipeline import SCHEMA_VERSION

    got = client.post("/api/artifacts", files={"bundle": (
        "a.zip", _bundle_with(_real(version=SCHEMA_VERSION + 1)))})
    assert got.status_code == 422
    assert "MW0114" in got.json()["detail"] and "MD0207" in got.json()["detail"]


def test_a_bundle_with_an_unknown_field_is_refused(client):
    got = client.post("/api/artifacts", files={"bundle": (
        "a.zip", _bundle_with(_real(surprise=1)))})
    assert got.status_code == 422
    assert "MW0114" in got.json()["detail"] and "surprise" in got.json()["detail"]


def test_a_version_ten_bundle_is_admitted_and_read_upgraded(client):
    from support.paths import ROOT
    from wiener_api.services.artifacts import pipeline_of

    old = (ROOT / "tests/fixtures/old-pipelines/v10.yml").read_text()
    got = client.post("/api/artifacts", files={"bundle": ("a.zip", _bundle_with(old))})
    assert got.status_code == 201, got.text
    pipeline = pipeline_of(got.json()["artifact_id"])
    assert pipeline is not None and pipeline.input_form == "samplesheet"


def test_an_artifact_stored_before_the_check_still_runs(client, tmp_path):
    """The strict reading is the upload's; an artifact stored before it, with a file that cannot
    be read, is not refused at launch (review of audit 5)."""
    from comeni_core.artifact.pipeline import SCHEMA_VERSION
    from wiener_api.services.artifacts import pipeline_of, run_identity
    from wiener_api.settings import settings

    stored = settings.artifact_root / "stored-before"
    stored.mkdir(parents=True)
    (stored / "main.nf").write_text("workflow {}\n")
    (stored / "pipeline.yml").write_text(_real(version=SCHEMA_VERSION + 1))
    assert run_identity("stored-before")
    assert pipeline_of("stored-before") is None
