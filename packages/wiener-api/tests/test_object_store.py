"""The object store's contract (#618): every implementation behaves the same. S3 runs its real
boto3 paths against moto's in-process S3, so no account and no network."""

import pytest
from moto import mock_aws
from wiener_api.runners.s3 import S3Store
from wiener_api.runners.store import MemoryStore, StoreError


@pytest.fixture(params=["memory", "s3"])
def store(request):
    if request.param == "memory":
        yield MemoryStore("mem://lab/comeni")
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
    assert store.uri("runs/r1/x").endswith("lab/comeni/runs/r1/x")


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
