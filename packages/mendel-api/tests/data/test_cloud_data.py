"""A cloud folder on Data (#516): ticked by its URI, listed and measured through Wiener, which
holds the keys; read in place by the run. Wiener is an `httpx.MockTransport` answering as its
routes do."""

import httpx
import pytest
from mendel_api.services.data import files as data_files
from mendel_api.services.data import scan as scanning
from mendel_api.services.data.bindings import _gone
from mendel_api.services.data.files import WienerSources
from mendel_api_tests.data import PAIR, draft, tick, view
from mendel_api_tests.database import reachable

ROOT = "s3://lab-data/runs/"
R1, R2 = (p.read_bytes() for p in PAIR)
OBJECTS = {f"{ROOT}2026/L01_R1.fq.gz": (R1, "etag-1"), f"{ROOT}2026/L01_R2.fq.gz": (R2, "etag-2")}


@pytest.fixture
def wiener(monkeypatch):
    seen = {"heads": [], "auth": set()}

    def answer(request: httpx.Request) -> httpx.Response:
        seen["auth"].add(request.headers.get("authorization"))
        path = request.url.path
        if path == "/api/wiener/sources":
            return httpx.Response(
                200,
                json={
                    "sources": [{"name": "lab-bucket", "uri": ROOT, "label": "Lab", "kind": "s3"}],
                    "unusable": [],
                },
            )
        if path.endswith("/browse"):
            folder = request.url.params["uri"]
            if not folder.startswith(ROOT):
                return httpx.Response(422, json={"detail": f"{folder} is not in Lab"})
            return httpx.Response(
                200,
                json={
                    "uri": folder,
                    "folders": [],
                    "files": [
                        {
                            "name": uri.rsplit("/", 1)[1],
                            "uri": uri,
                            "size": len(body),
                            "version": tag,
                        }
                        for uri, (body, tag) in OBJECTS.items()
                        if uri.rsplit("/", 1)[0] + "/" == folder
                    ],
                },
            )
        if path.endswith("/head"):
            import json

            asked = json.loads(request.content)
            seen["heads"].append(asked["uri"])
            return httpx.Response(200, content=OBJECTS[asked["uri"]][0][: asked["size"]])
        return httpx.Response(404)

    client = WienerSources(
        "http://wiener",
        "wiener-token",
        client=httpx.Client(
            base_url="http://wiener",
            transport=httpx.MockTransport(answer),
            headers={"Authorization": "Bearer wiener-token"},
        ),
    )
    monkeypatch.setattr(data_files, "_client", client)
    return seen


def test_a_cloud_file_reads_its_head_through_wiener_and_keys_on_its_version(wiener):
    [first, second] = data_files.cloud().files(f"{ROOT}2026/")
    assert (first.name, first.folder_name, first.size()) == ("L01_R1.fq.gz", "2026", len(R1))
    assert first.head(10) == R1[:10] and wiener["heads"] == [f"{ROOT}2026/L01_R1.fq.gz"]
    assert first.key_part() == [f"{ROOT}2026/L01_R1.fq.gz", len(R1), "etag-1"]
    assert wiener["auth"] == {"Bearer wiener-token"}


def test_a_folder_outside_every_source_says_so(wiener):
    with pytest.raises(data_files.CloudError, match="no cloud data source"):
        data_files.cloud().files("s3://someone-else/x/")


def test_bindings_do_not_look_for_a_cloud_file_on_this_machine():
    assert _gone([f"{ROOT}2026/L01_R1.fq.gz", "/nowhere/x.fq.gz"]) == ["x.fq.gz"]


needs_db = pytest.mark.skipif(not reachable(), reason="needs throwaway Postgres")


@needs_db
def test_a_ticked_cloud_folder_is_scanned_like_a_local_one_and_reused(clean, client, root, wiener):
    d = draft(client)
    assert tick(client, d, f"{ROOT}2026").status_code == 200
    assert view(client, d)["folders"] == [f"{ROOT}2026/"]
    scanning.scan(d, who="ana")
    [sample] = view(client, d)["samples"]
    assert sample["name"] == "L01" and sample["files"] == list(OBJECTS)
    assert sample["type_id"] == "fastq.reads"
    assert len(wiener["heads"]) == 2
    scanning.scan(d, who="ana")
    assert len(wiener["heads"]) == 2, "unchanged objects (same ETag) are not read again"


@needs_db
def test_a_cloud_folder_that_climbs_is_refused_when_ticked(clean, client):
    refused = tick(client, draft(client), "s3://lab-data/runs/../secrets")
    assert refused.status_code == 422 and "MI0221" in refused.text
