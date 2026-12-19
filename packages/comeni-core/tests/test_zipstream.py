"""A zip written as it is sent: what it holds, that it is the same each time, and that a file
which changes on the way out breaks the download rather than shortening it."""

import hashlib
import io
import os
import tracemalloc
import zipfile

import pytest
from comeni_core.zipstream import CHECKSUMS, Entry, stream


def _zip(entries) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(b"".join(stream(entries))))


@pytest.fixture
def entries(tmp_path):
    reads = tmp_path / "reads.fastq.gz"
    reads.write_bytes(os.urandom(5000))
    return [Entry("README.md", b"hello " * 100), Entry("data/reads.fastq.gz", reads),
            Entry("run.sh", b"#!/bin/bash\n", executable=True)]


def test_entries_round_trip(entries, tmp_path):
    got = _zip(entries)
    assert got.testzip() is None
    assert got.read("README.md") == b"hello " * 100
    assert got.read("data/reads.fastq.gz") == (tmp_path / "reads.fastq.gz").read_bytes()


def test_same_entries_same_bytes(entries):
    assert b"".join(stream(entries)) == b"".join(stream(entries))
    assert {i.date_time for i in _zip(entries).infolist()} == {(1980, 1, 1, 0, 0, 0)}


def test_files_are_stored_and_text_is_deflated(entries):
    got = _zip(entries)
    assert got.getinfo("data/reads.fastq.gz").compress_type == zipfile.ZIP_STORED
    assert got.getinfo("README.md").compress_type == zipfile.ZIP_DEFLATED


def test_executable_mode(entries):
    got = _zip(entries)
    assert (got.getinfo("run.sh").external_attr >> 16) & 0o777 == 0o755
    assert (got.getinfo("README.md").external_attr >> 16) & 0o777 == 0o644


def test_checksums_are_last_and_match(entries):
    got = _zip(entries)
    assert got.namelist() == [e.name for e in entries] + [CHECKSUMS]
    lines = got.read(CHECKSUMS).decode().splitlines()
    assert len(lines) == len(entries)
    for line in lines:
        digest, name = line.split("  ", 1)
        assert digest == hashlib.sha256(got.read(name)).hexdigest()


def test_a_file_that_shrinks_breaks_the_stream(tmp_path):
    reads = tmp_path / "reads.bam"
    reads.write_bytes(os.urandom(400_000))
    parts = stream([Entry("reads.bam", reads)], chunk=100_000)
    received = [next(parts)]
    os.truncate(reads, 150_000)
    with pytest.raises(OSError, match="changed"):
        for part in parts:
            received.append(part)
    assert not zipfile.is_zipfile(io.BytesIO(b"".join(received)))


def test_a_file_that_grows_breaks_the_stream(tmp_path):
    reads = tmp_path / "reads.bam"
    reads.write_bytes(os.urandom(400_000))
    parts = stream([Entry("reads.bam", reads)], chunk=100_000)
    next(parts)
    with reads.open("ab") as more:
        more.write(b"x" * 10)
    with pytest.raises(OSError, match="changed"):
        list(parts)


@pytest.mark.parametrize("names", [["a", "a"], ["../x"], ["/x"], ["a/../../x"], [CHECKSUMS]])
def test_a_repeated_or_climbing_name_is_refused(names):
    with pytest.raises(ValueError):
        list(stream([Entry(name, b"") for name in names]))


@pytest.mark.slow
def test_memory_does_not_grow_with_the_file(tmp_path):
    big = tmp_path / "big.bam"
    size = 5 * 1024**3
    with big.open("wb") as handle:
        handle.truncate(size)
    tracemalloc.start()
    sent = sum(len(part) for part in stream([Entry("big.bam", big)]))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert sent > size
    assert peak < 32 * 1024**2
