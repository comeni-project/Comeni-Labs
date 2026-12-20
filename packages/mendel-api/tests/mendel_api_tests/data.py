"""Helpers for the data tests (#511): make a draft, write paired reads, tick folders, read the
analysis's data."""

import os
from pathlib import Path

import pytest
from comeni_core.data.dataset import DataFile, Dataset, Reference, Sample
from comeni_core.data.fact import Fact
from comeni_core.data.key import keys
from fastapi.testclient import TestClient
from mendel_agent.main import create_app
from mendel_api import jobs
from mendel_api.services.data.files import LocalFile
from mendel_api.settings import settings
from support.paths import ROOT

PAIR = sorted((ROOT / "registry/measurers/formats/fastq/piece/fixtures/pair_150").glob("*.gz"))


def draft(client) -> str:
    made = client.post("/api/pipeline/drafts", json={"graph": {"nodes": [], "edges": []}})
    return made.json()["id"]


def pairs(folder, *stems):
    folder.mkdir(parents=True, exist_ok=True)
    r1, r2 = PAIR
    for stem in stems:
        (folder / f"{stem}_R1.fq.gz").write_bytes(r1.read_bytes())
        (folder / f"{stem}_R2.fq.gz").write_bytes(r2.read_bytes())
    return folder


def tick(client, draft_id, *folders):
    return client.put(f"/api/data/{draft_id}/folders", json={"folders": [str(f) for f in folders]})


def view(client, draft_id):
    return client.get(f"/api/data/{draft_id}").json()


def ids(client, draft_id) -> dict[str, str]:
    """Each sample's id by its name, as the page sends it back."""
    return {s["name"]: s["id"] for s in view(client, draft_id)["samples"]}


def a_file(path) -> DataFile:
    """A recorded file; one that exists is stamped as a scan stamps it."""
    path = str(path)
    if os.path.isfile(path):
        return LocalFile(Path(path)).record()
    return DataFile(at=path, name=path.rsplit("/", 1)[-1], folder=path.rpartition("/")[0])


def sample(name, files=(), type_id="fastq.reads", left_out=False, **facts) -> Sample:
    """A sample as a scan makes it. Given no files, it has one of its own."""
    return Sample(name=name, key=keys([name])[0],
                  files=[a_file(f) for f in files or [f"/nowhere/{name}"]], outcome="measured",
                  type_id=type_id, left_out=left_out,
                  facts=[Fact(measurement=k, value=v) for k, v in facts.items()])


def reference(path, type_id) -> Reference:
    return Reference(file=a_file(path), type_id=type_id)


def dataset(samples=(), references=(), columns=None) -> Dataset:
    """`columns` by sample name, as a test says them."""
    who = {s.name: s.identity for s in samples}
    return Dataset(samples=list(samples), references=list(references), labels={
        column: {who[name]: value for name, value in values.items()}
        for column, values in (columns or {}).items()})


@pytest.fixture
def root(tmp_path, monkeypatch):
    base = tmp_path / "data"
    base.mkdir()
    monkeypatch.setattr(settings, "data_roots", [base])
    return base


@pytest.fixture
def client(monkeypatch):
    queued = []

    async def enqueue(name, *args, job_id=None, queue=jobs.DEFAULT_QUEUE, expires=None):
        queued.append((name, args, job_id))
        return True

    monkeypatch.setattr(jobs, "enqueue", enqueue)
    app = TestClient(create_app())
    app.queued = queued
    return app
