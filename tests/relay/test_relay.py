"""**The relay**: one analysis goes from its folders to its results, through both apps and for every
place it can be sent, and at each handover what is passed on is what was received (audit 3).

Samples share file names, one name is a command, and one is linked: what has gone wrong before. Only
Nextflow and the clouds are stood in for (`wiener_places`).
"""

import contextlib
import csv
import io
import json
import os
import subprocess
import sys
import zipfile
from types import SimpleNamespace

import pytest
import yaml
from comeni_core.artifact.bundle import Bundle
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.data.dataset import Dataset
from fastapi.testclient import TestClient
from mendel_api import settings as mendel_settings
from mendel_api.db import session_scope
from mendel_api.models import PipelineDraft
from mendel_api.services.data import scan as scanning
from mendel_api_tests.building import clean as clean
from mendel_api_tests.data import client as client
from mendel_api_tests.data import pairs, tick, view
from mendel_api_tests.data import root as root
from mendel_api_tests.database import reachable
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from support.goals import KNOWN
from wiener_places import PLACES, OverSsh, programs

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")

NEXTFLOW = """#!{python}
# Publishes one file a sample, as a step would, named by what the samplesheet calls it.
import csv, json, pathlib, sys
args = dict(zip(sys.argv, sys.argv[1:]))
out = pathlib.Path(args["--outdir"]) / "samtools_sort"
out.mkdir(parents=True)
with open(json.load(open(args["-params-file"]))["input"]) as sheet:
    for row in csv.DictReader(sheet):
        (out / (row["sample"] + ".bam")).write_text(row["sample"])
"""


@pytest.fixture
def analysis(clean, client, root, monkeypatch, tmp_path):
    """Four samples in three folders and two references, a pipeline built for them, and saved."""
    monkeypatch.setattr(mendel_settings, "model_access",
                        lambda *a, **k: SimpleNamespace(model="chatgpt/gpt", base_url=None))
    monkeypatch.setattr(mendel_settings.settings, "draft_root", tmp_path / "drafts")
    wt, ko = pairs(root / "wt", "reads"), pairs(root / "ko", "reads", "S1$(id -u)")
    links = root / "named"
    links.mkdir()
    store = pairs(root / "store", "L7_0001")
    for n in (1, 2):
        os.symlink(store / f"L7_0001_R{n}.fq.gz", links / f"patientA_R{n}.fq.gz")
    (root / "genome.fasta").write_text(">chrI\nACGT\n")
    (root / "genes.gtf").write_text('chrI\tx\texon\t1\t4\t.\t+\t.\tgene_id "g";\n')
    # Every file has bytes of its own, so reading another sample's is seen.
    for n, path in enumerate(sorted(root.rglob("*_R?.fq.gz"))):
        if not path.is_symlink():
            data = bytearray(path.read_bytes())
            data[4] = n + 1  # the time in a gzip's header: the same reads, other bytes
            path.write_bytes(data)
    base = "/api/pipeline/authoring"
    session = client.post(base, json={"prompt": "gene counts"}).json()["session"]
    at, d = session["id"], session["draft_id"]
    tick(client, d, wt, ko, links)
    scanning.scan(d, who="ana")
    for name, kind in (("genome.fasta", "genome.fasta"), ("genes.gtf", "annotation.gtf")):
        client.post(f"/api/data/{d}/references", json={"path": str(root / name), "type_id": kind})
    scanning.scan(d, who="ana")

    def change(**what):
        answer = client.post(f"{base}/{at}/changes", json={"change": what})
        assert answer.status_code == 200, answer.text

    change(kind="want", subject="counts.matrix")
    change(kind="require", subject="counts.matrix", states=["gene_level"])
    change(kind="measurement", subject="strandedness", value=KNOWN["strandedness"])
    return SimpleNamespace(client=client, draft=d, session=at, change=change)


@pytest.fixture
def wiener(tmp_path, monkeypatch):
    """The run service, on a database of its own in memory."""
    from fakeredis import FakeAsyncRedis, FakeRedis, FakeServer
    from wiener_api import db, jobs
    from wiener_api.main import create_app
    from wiener_api.services import stream
    from wiener_api.settings import settings

    server = FakeServer()
    monkeypatch.setattr(stream, "_client", FakeRedis(server=server, decode_responses=True))
    monkeypatch.setattr(stream, "_async_client",
                        FakeAsyncRedis(server=server, decode_responses=True))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    db.Base.metadata.create_all(engine)
    made = sessionmaker(bind=engine, expire_on_commit=False)()

    @contextlib.contextmanager
    def scope():
        try:
            yield made
            made.commit()
        except Exception:
            made.rollback()
            raise

    async def enqueue(name, *args):
        return None

    monkeypatch.setattr(db, "session_scope", scope)
    monkeypatch.setattr(jobs, "enqueue", enqueue)
    monkeypatch.setattr(settings, "artifact_root", tmp_path / "artifacts")
    monkeypatch.setattr(settings, "work_root", tmp_path / "runs")
    monkeypatch.setattr(settings, "data_roots", [tmp_path / "data"])
    yield TestClient(create_app())
    made.close()


def _saved(analysis) -> Pipeline:
    answer = analysis.client.post(f"/api/pipeline/drafts/{analysis.draft}/keep", json={})
    assert answer.status_code == 200, answer.text
    text = analysis.client.get(f"/api/pipeline/drafts/{analysis.draft}/artifact").json()["text"]
    return Pipeline.model_validate(yaml.safe_load(text))


def _held(rows: list[dict], read) -> dict[str, tuple[bytes, bytes]]:
    return {row["sample"]: (read(row["reads_1"]), read(row["reads_2"])) for row in rows}


def _measured(data: Dataset) -> dict[str, tuple[bytes, bytes]]:
    """Each sample's own bytes, from where the scan found them."""
    found = {}
    for sample in data.samples:
        one, two = sample.files
        with open(one.at, "rb") as first, open(two.at, "rb") as second:
            found[sample.key] = (first.read(), second.read())
    return found


def test_the_folders_are_one_dataset(analysis):
    got = view(analysis.client, analysis.draft)
    assert sorted(s["name"] for s in got["samples"]) == ["S1$(id -u)", "patientA", "reads",
                                                         "reads#2"]
    assert got["checks"] == []


@pytest.mark.parametrize("where", PLACES, ids=lambda place: place.name)
def test_what_was_measured_is_what_is_read_and_what_was_built_is_what_runs(
        analysis, wiener, where, tmp_path, monkeypatch):
    from wiener_api.services import launcher
    from wiener_api.services.manifest import Manifest

    saved = _saved(analysis)
    d = analysis.draft
    with session_scope() as db:
        row = db.get(PipelineDraft, d)
        built, kept, runs = row.build_identity, row.kept_build, row.kept_runs
    assert built == kept, "what was built is what was saved"
    assert saved.emitted.runs == runs

    # Mendel → the browser → Wiener.
    bound = analysis.client.get(f"/api/data/{d}/bindings").json()
    assert bound["missing"] == []
    data = Dataset.model_validate(bound["data"])
    assert len(data.samples) == 4 and len(data.references) == 2
    archive = analysis.client.get(f"/api/pipeline/drafts/{d}/bundle").content
    stored = wiener.post("/api/artifacts", files={"bundle": ("p.zip", archive)}).json()
    sent = wiener.post("/api/runs", json={"artifact_id": stored["artifact_id"],
                                          "params": bound["params"], "data": bound["data"]})
    assert sent.status_code == 202, sent.text
    run_id = sent.json()["run_id"]
    assert wiener.get("/api/runs").json()["runs"][0]["run_identity"] == runs

    # Wiener → where it runs.
    programs(tmp_path, monkeypatch)
    nextflow = tmp_path / "programs" / "nextflow"
    nextflow.write_text(NEXTFLOW.format(python=sys.executable))
    nextflow.chmod(0o755)
    (tmp_path / "place").mkdir()
    (tmp_path / "place" / "data").symlink_to(tmp_path / "data")
    place = where(tmp_path / "place")
    monkeypatch.setattr(launcher, "runner_for", lambda run: place.runner)
    spawned = []
    monkeypatch.setattr(launcher, "_spawn", lambda argv, cwd, env=None: spawned.append(
        (argv, env)) or SimpleNamespace(pid=os.getpid(), wait=lambda: 0))
    monkeypatch.setattr(launcher, "_watch", lambda *a: None)
    assert launcher.launch(run_id), launcher.stopped_because(run_id)
    workdir = launcher.work_dir(run_id)
    assert Bundle.in_directory(workdir).identity == runs, "what was saved is what runs"
    [(argv, env)] = spawned
    if issubclass(where, OverSsh):
        done = subprocess.run(argv, cwd=workdir, env={**os.environ, **env}, capture_output=True)
        assert done.returncode == 0, done.stdout.decode() + done.stderr.decode()
        there = tmp_path / "place" / "cluster" / "runs" / run_id
        assert Bundle.in_directory(there).identity == runs, "and what runs on the cluster"

    params = json.loads(launcher.params_path(run_id).read_text())
    rows = list(csv.DictReader(io.StringIO(place.read(params["input"]).decode())))
    assert _held(rows, place.read) == _measured(data), "each sample reads its own files"
    assert place.read(params["fasta"]).startswith(b">chrI")

    # What the run keeps is what was measured.
    manifest = Manifest.of(workdir)
    assert manifest.data.identity == data.identity
    assert len(manifest.delivered) == 10

    if issubclass(where, OverSsh):
        listed = wiener.get(f"/api/runs/{run_id}/results").json()
        assert listed["home"]["state"] == "home"
        assert {f["name"].removesuffix(".bam") for f in listed["files"]} == {
            s.key for s in manifest.data.samples}, "each output names a sample of this run"


def test_a_download_is_the_same_relay(analysis):
    saved, d = _saved(analysis), analysis.draft
    data = Dataset.model_validate(
        analysis.client.get(f"/api/data/{d}/bindings").json()["data"])
    answer = analysis.client.get(f"/api/pipeline/drafts/{d}/download",
                                 params={"include": ["pipeline", "samples", "references"]})
    assert answer.status_code == 200, answer.text[:300]
    with zipfile.ZipFile(io.BytesIO(answer.content)) as zipped:
        held = {name: zipped.read(name) for name in zipped.namelist()}
    assert Bundle.of(held.items()).identity == saved.emitted.runs
    rows = list(csv.DictReader(io.StringIO(held["data/samplesheet.csv"].decode())))
    assert _held(rows, held.__getitem__) == _measured(data)


def _in_any_order(drawn: list[dict]) -> list[str]:
    return sorted(json.dumps(one, sort_keys=True) for one in drawn)


def test_a_run_is_shown_as_it_was_after_its_analysis_changes(analysis, wiener):
    """P7, I5: a run's page drew the pipeline and samples the analysis has today."""
    def drawn(run_id: str) -> dict:
        text = wiener.get(f"/api/runs/{run_id}/pipeline").text
        answer = analysis.client.post("/api/pipeline/drawing", json={"text": text})
        assert answer.status_code == 200, answer.text
        return answer.json()

    _saved(analysis)
    d = analysis.draft
    bound = analysis.client.get(f"/api/data/{d}/bindings").json()
    archive = analysis.client.get(f"/api/pipeline/drafts/{d}/bundle").content
    stored = wiener.post("/api/artifacts", files={"bundle": ("p.zip", archive)}).json()
    run_id = wiener.post("/api/runs", json={
        "artifact_id": stored["artifact_id"], "params": bound["params"],
        "data": bound["data"]}).json()["run_id"]
    before, kept = drawn(run_id), wiener.get(f"/api/runs/{run_id}/manifest").json()
    on_canvas = analysis.client.get(f"/api/pipeline/authoring/{analysis.session}").json()["canvas"]
    for part in (lambda c: c["graph"]["edges"], lambda c: c["steps"], lambda c: c["channels"]):
        assert _in_any_order(part(before)) == _in_any_order(part(on_canvas)), "as Build drew it"

    analysis.change(kind="want", subject="qc.report")
    sample = view(analysis.client, d)["samples"][0]
    analysis.client.post(f"/api/data/{d}/fixes", json={"kind": "leave_out", "sample": sample["id"]})
    now = analysis.client.get(f"/api/pipeline/authoring/{analysis.session}").json()["canvas"]
    assert now["graph"] != on_canvas["graph"], "the analysis is another pipeline now"
    assert drawn(run_id) == before
    assert wiener.get(f"/api/runs/{run_id}/manifest").json() == kept


def test_a_file_naming_a_tool_this_registry_lost_is_still_drawn(analysis):
    saved = _saved(analysis)
    text = analysis.client.get(f"/api/pipeline/drafts/{analysis.draft}/artifact").json()["text"]
    sort = next(s for s in saved.steps if s.id == "samtools_sort")
    old = text.replace(sort.module.contract_id, sort.module.contract_id.split("@")[0] + "@0.1")
    got = analysis.client.post("/api/pipeline/drawing", json={"text": old})
    assert got.status_code == 200, got.text
    [step] = [s for s in got.json()["steps"] if s["id"] == "samtools_sort"]
    assert [p["name"] for p in step["ports"] if p["side"] == "in"] == ["bam"]
