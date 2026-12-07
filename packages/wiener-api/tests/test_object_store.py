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
