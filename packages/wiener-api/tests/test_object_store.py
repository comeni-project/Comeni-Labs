"""The object store's contract (#618): every implementation behaves the same. S3 runs its real
boto3 paths against moto's in-process S3; Azure Blob runs its real SDK against Azurite, Microsoft's
emulator, at `AZURITE_BLOB_URL` (a CI service; skipped where none answers). No account, no cloud."""

import os
import secrets

import pytest
from moto import mock_aws
from wiener_api.runners.azure_blob import AzureBlobStore
from wiener_api.runners.s3 import S3Store
from wiener_api.runners.store import MemoryStore, StoreError

AZURITE = os.environ.get("AZURITE_BLOB_URL", "http://127.0.0.1:10000/devstoreaccount1")
AZURITE_ACCOUNT = "devstoreaccount1"
# Azurite's well-known development key: public, documented, and accepted only by the emulator.
AZURITE_KEY = ("Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/"
               "KBHBeksoGMGw==")


def _azurite_container():
    from azure.core.exceptions import AzureError
    from azure.storage.blob import BlobServiceClient

    name = f"lab{secrets.token_hex(4)}"
    try:
        service = BlobServiceClient(AZURITE, credential={"account_name": AZURITE_ACCOUNT,
                                                         "account_key": AZURITE_KEY},
                                    retry_total=0, connection_timeout=2)
        service.create_container(name)
    except AzureError:
        # In CI an unreachable emulator is a failure, not a skip: a store test that never runs
        # is green by not running (`COMENI_REQUIRE_DB` is the same rule for Postgres).
        if os.environ.get("COMENI_REQUIRE_AZURITE"):
            raise
        pytest.skip("no Azurite answers at AZURITE_BLOB_URL")
    return name


@pytest.fixture(params=["memory", "s3", "azure"])
def store(request):
    if request.param == "memory":
        yield MemoryStore("mem://lab/comeni")
        return
    if request.param == "azure":
        container = _azurite_container()
        yield AzureBlobStore(AZURITE_ACCOUNT, container, "comeni/", account_key=AZURITE_KEY,
                             endpoint=AZURITE)
        return
    with mock_aws():
        import boto3

        boto3.client("s3", region_name="eu-west-1").create_bucket(
            Bucket="lab", CreateBucketConfiguration={"LocationConstraint": "eu-west-1"})
        yield S3Store("lab", "comeni/", region="eu-west-1", access_key_id="k",
                      secret_access_key="s")


def _file(tmp_path, name="a.fq.gz", body=b"reads"):
    path = tmp_path / name
    path.write_bytes(body)
    return path


def test_a_put_object_exists_under_the_prefix_and_its_uri_names_it(store, tmp_path):
    store.put(_file(tmp_path), "runs/r1/inputs/reads/a.fq.gz")
    assert store.exists("runs/r1/inputs/reads/a.fq.gz")
    assert not store.exists("runs/r1/inputs/reads/b.fq.gz")
    assert store.uri("runs/r1/x").endswith("/comeni/runs/r1/x")


def test_deleting_a_prefix_takes_only_what_is_under_it(store, tmp_path):
    for key in ("runs/r1/a", "runs/r1/work/b", "runs/r10/c", "runs/r2/d"):
        store.put(_file(tmp_path), key)
    assert store.delete("runs/r1") == 2
    assert not store.exists("runs/r1/a") and not store.exists("runs/r1/work/b")
    assert store.exists("runs/r10/c") and store.exists("runs/r2/d")


def test_check_writes_reads_and_deletes_one_object(store):
    assert store.check() == []
    assert not store.exists(".comeni-check")


def test_a_missing_bucket_is_a_store_error_naming_it_and_no_secret(tmp_path):
    with mock_aws():
        gone = S3Store("no-such-bucket", "p", region="eu-west-1", access_key_id="AKIDEXAMPLE",
                       secret_access_key="very-secret")
        with pytest.raises(StoreError) as refused:
            gone.put(_file(tmp_path), "x")
        assert "no-such-bucket" in str(refused.value)
        assert "very-secret" not in str(refused.value) and "AKIDEXAMPLE" not in str(refused.value)
        assert gone.check() and "no-such-bucket" in gone.check()[0].what


def test_a_missing_container_is_a_store_error_naming_it_and_no_key(tmp_path):
    _azurite_container()
    gone = AzureBlobStore(AZURITE_ACCOUNT, "no-such-container", "p", account_key=AZURITE_KEY,
                          endpoint=AZURITE)
    with pytest.raises(StoreError) as refused:
        gone.put(_file(tmp_path), "x")
    assert "no-such-container" in str(refused.value) and AZURITE_KEY not in str(refused.value)


def test_a_folder_lists_its_own_files_with_size_and_version_and_its_sub_folders(store, tmp_path):
    store.put(_file(tmp_path, "a.fq.gz", b"aaaa"), "data/run1/a.fq.gz")
    store.put(_file(tmp_path, "b.fq.gz", b"bb"), "data/run1/b.fq.gz")
    store.put(_file(tmp_path, "c.fq.gz", b"c"), "data/run1/lane2/c.fq.gz")
    store.put(_file(tmp_path, "d.fq.gz", b"d"), "data/run10/d.fq.gz")
    listed = store.list("data/run1")
    assert [(f.name, f.size) for f in listed.files] == [("a.fq.gz", 4), ("b.fq.gz", 2)]
    assert all(f.version for f in listed.files), "a version to key reuse on (#570)"
    assert listed.folders == ["lane2"]
    assert store.list("data").folders == ["run1", "run10"]
    assert store.list("nothing-here").files == []


def test_a_head_is_the_first_bytes_only(store, tmp_path):
    store.put(_file(tmp_path, "a.fq.gz", b"0123456789"), "data/a.fq.gz")
    assert store.head("data/a.fq.gz", 4) == b"0123"
    assert store.head("data/a.fq.gz", 100) == b"0123456789"


def test_a_signed_url_reads_exactly_its_object(store, tmp_path, request):
    """#651: what Nextflow is given for a cloud file on this machine or a cluster. Read-only,
    one object, and a key with a space and a `+` is encoded once and still read."""
    from datetime import timedelta
    from urllib.parse import quote

    import requests

    store.put(_file(tmp_path, body=b"@r1\nACGT\n"), "2026/a b+c.fq.gz")
    url = store.signed_url("2026/a b+c.fq.gz", timedelta(minutes=5))
    assert quote("a b+c.fq.gz") in url
    if isinstance(store, MemoryStore):
        assert url.startswith("https://memory.invalid/")
        return
    assert url.startswith(("https://", "http://127.0.0.1"))
    assert requests.get(url, timeout=10).content == b"@r1\nACGT\n"


def test_a_signed_url_lasts_only_its_time_to_live(store, tmp_path):
    """Seven days for a run (`sources.LINK_TTL`); an expired link reads nothing."""
    import time
    from datetime import timedelta

    import requests

    store.put(_file(tmp_path), "x.fq.gz")
    if isinstance(store, S3Store):
        url = store.signed_url("x.fq.gz", timedelta(days=7))
        assert "X-Amz-Expires=604800" in url
        return
    if isinstance(store, MemoryStore):
        assert "expires=1" in store.signed_url("x.fq.gz", timedelta(seconds=1))
        return
    url = store.signed_url("x.fq.gz", timedelta(seconds=1))
    time.sleep(2.5)
    assert requests.get(url, timeout=10).status_code == 403


def test_a_store_builds_its_cloud_client_when_first_used_not_when_listed(monkeypatch):
    """Listing places builds each place: a cloud client made then cost tens of milliseconds on
    every listing, for a name and a label. It is made the first time the store is used."""
    import boto3
    from wiener_api.runners.s3 import S3Store

    made = []
    monkeypatch.setattr(boto3.session, "Session", lambda **kw: made.append(kw) or _Session())
    store = S3Store("bucket", "runs", region="eu-west-1", access_key_id="a", secret_access_key="b")
    assert made == []
    store.uri("x")
    assert made == []
    assert store._client is not None and len(made) == 1
    assert store._client is store._client and len(made) == 1


class _Session:
    def client(self, *args, **kwargs):
        return object()
