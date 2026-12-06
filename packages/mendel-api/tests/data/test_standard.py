"""Standard references (#514): verified before use, state read from disk. No network: every
request goes to an `httpx.MockTransport`."""

import gzip
import hashlib
from datetime import timedelta

import httpx
import pytest
from comeni_core.declared.vocabulary import StandardFile, StandardSet, StandardSetFile
from mendel_api.services.data import standard

GENOME = b">chr1\nACGT\n" * 100
GTF = b"chr1\tx\tgene\t1\t4\t.\t+\t.\tgene_id \"g\";\n"


def _file(url, body, *, unpack="gzip", sha=None, size=None):
    return StandardFile(set="tiny", label="Tiny", url=url,
                        sha256=sha or hashlib.sha256(body).hexdigest(),
                        size=size or len(body), unpack=unpack, licence="free")


def _set(*files):
    return StandardSet(set="tiny", label="Tiny", files=[
        StandardSetFile(type_id=t, file=f) for t, f in files])


def _served(routes, seen=None):
    def answer(request):
        if seen is not None:
            seen.append(str(request.url))
        body = routes.get(str(request.url))
        return httpx.Response(200, content=body) if body is not None else httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(answer))


def _tiny():
    genome_gz, gtf_gz = gzip.compress(GENOME), gzip.compress(GTF)
    files = (("genome.fasta", _file("https://x.org/g.fa.gz", genome_gz)),
             ("annotation.gtf", _file("https://x.org/a.gtf.gz", gtf_gz)))
    routes = {"https://x.org/g.fa.gz": genome_gz, "https://x.org/a.gtf.gz": gtf_gz}
    return _set(*files), routes


def test_a_set_is_downloaded_verified_unpacked_and_then_ready(tmp_path):
    tiny, routes = _tiny()
    assert standard.state(tmp_path, tiny).state == "absent"
    standard.download(tmp_path, tiny, client=_served(routes))
    assert (tmp_path / "tiny" / "g.fa").read_bytes() == GENOME
    assert (tmp_path / "tiny" / "a.gtf").read_bytes() == GTF
    assert standard.state(tmp_path, tiny).state == "ready"
    shown = standard.view(tmp_path, tiny)
    assert [f.path for f in shown.files] == [str(tmp_path / "tiny" / "g.fa"),
                                             str(tmp_path / "tiny" / "a.gtf")]
    assert not list((tmp_path / "tiny").glob("*.part"))


def test_a_checksum_mismatch_deletes_the_file_and_fails_the_set(tmp_path):
    tiny, routes = _tiny()
    routes["https://x.org/a.gtf.gz"] = gzip.compress(b"tampered")[:len(routes["https://x.org/a.gtf.gz"])]
    with pytest.raises(standard.Failed, match="checksum"):
        standard.download(tmp_path, tiny, client=_served(routes))
    assert not (tmp_path / "tiny" / "a.gtf").exists()
    assert not list((tmp_path / "tiny").glob("*.part"))
    status = standard.state(tmp_path, tiny)
    assert status.state == "failed" and "checksum" in status.why


def test_more_bytes_than_declared_are_refused(tmp_path):
    body = b"x" * 100
    tiny = _set(("genome.fasta", _file("https://x.org/g.fa", body, unpack="none", size=10)))
    with pytest.raises(standard.Failed, match="more than the 10 bytes"):
        standard.download(tmp_path, tiny, client=_served({"https://x.org/g.fa": body}))


def test_too_little_disk_makes_no_request(tmp_path, monkeypatch):
    tiny, routes = _tiny()
    seen = []
    monkeypatch.setattr(standard.shutil, "disk_usage", lambda _: type("U", (), {"free": 1})())
    with pytest.raises(standard.Failed, match="MiB free"):
        standard.download(tmp_path, tiny, client=_served(routes, seen))
    assert seen == []


def test_a_missing_file_reads_as_absent_and_a_stalled_download_as_failed(tmp_path, monkeypatch):
    tiny, routes = _tiny()
    standard.download(tmp_path, tiny, client=_served(routes))
    (tmp_path / "tiny" / "g.fa").unlink()
    assert standard.state(tmp_path, tiny).state == "absent"
    standard._write(tmp_path / "tiny" / standard.PROGRESS,
                    {"done": 5, "at": standard._now().isoformat()})
    assert standard.state(tmp_path, tiny).state == "downloading"
    later = standard._now() + standard.STALE + timedelta(seconds=1)
    monkeypatch.setattr(standard, "_now", lambda: later)
    assert standard.state(tmp_path, tiny).state == "failed"


def test_a_server_error_fails_the_set_with_its_status(tmp_path):
    tiny, _ = _tiny()
    with pytest.raises(standard.Failed, match="404"):
        standard.download(tmp_path, tiny, client=_served({}))
    assert "404" in standard.state(tmp_path, tiny).why


# ---- the routes ----------------------------------------------------------------------------

from mendel_api_tests.database import reachable  # noqa: E402

needs_db = pytest.mark.skipif(not reachable(), reason="needs throwaway Postgres")


@pytest.fixture
def offered(tmp_path, monkeypatch):
    """The tiny set offered by the registry, a reference folder, and downloads switched on."""
    from mendel_api.routes import data as routes
    from mendel_api.settings import settings

    tiny, routes_served = _tiny()
    root = tmp_path / "references"
    root.mkdir()
    monkeypatch.setattr(routes, "_standard_sets", lambda: [tiny])
    monkeypatch.setattr(routes, "_downloads_on", lambda: True)
    monkeypatch.setattr(settings, "reference_root", root)
    monkeypatch.setattr(settings, "data_roots", [*settings.data_roots, root])
    return tiny, routes_served, root


@needs_db
def test_downloading_is_queued_once_and_refused_when_switched_off(offered, client, monkeypatch):
    from mendel_api.routes import data as routes

    listed = client.get("/api/data/standards").json()
    assert listed["enabled"] and [s["status"]["state"] for s in listed["sets"]] == ["absent"]
    queued = client.post("/api/data/standards/tiny/download")
    assert queued.status_code == 200 and queued.json()["status"]["state"] == "downloading"
    assert [(name, args) for name, args, _ in client.queued] == [
        ("download_standard_reference", ("tiny",))]
    assert client.post("/api/data/standards/nothing/download").status_code == 404
    monkeypatch.setattr(routes, "_downloads_on", lambda: False)
    off = client.post("/api/data/standards/tiny/download")
    assert off.status_code == 409 and "MI0230" in off.text


@needs_db
def test_a_ready_set_becomes_the_analysis_references_and_one_not_ready_is_refused(
        clean, offered, client):
    from mendel_api_tests.data import draft

    tiny, served, root = offered
    d = draft(client)
    refused = client.post(f"/api/data/{d}/standards/tiny")
    assert refused.status_code == 422 and "MI0231" in refused.text
    standard.download(root, tiny, client=_served(served))
    used = client.post(f"/api/data/{d}/standards/tiny")
    assert used.status_code == 200, used.text
    refs = {r["type_id"]: r["path"] for r in used.json()["references"]}
    assert refs == {"annotation.gtf": str(root / "tiny" / "a.gtf"),
                    "genome.fasta": str(root / "tiny" / "g.fa")}


@needs_db
def test_the_reference_folder_is_not_a_folder_to_tick(root, offered, client):
    """Its genomes are chosen as references, never scanned as somebody's samples."""
    _, _, references = offered
    listed = client.get("/api/data/tree").json()
    assert str(references) not in [f["path"] for f in listed["folders"]]
    assert listed["folders"], "the person's own data root is still listed"
    from mendel_api_tests.data import draft

    refused = client.put(f"/api/data/{draft(client)}/folders", json={"folders": [str(references)]})
    assert refused.status_code == 422 and "MI0221" in refused.text
