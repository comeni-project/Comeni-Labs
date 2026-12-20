"""One contract for everywhere a run can be sent: **each cell a task reads holds its own sample's
bytes** (audit 2: D1, D9). A new runner is added to `wiener_places.PLACES` and held to it."""

import csv
import io
import os
from pathlib import Path

import pytest
from comeni_core.data.dataset import DataFile
from comeni_core.data.key import keys
from support.awkward import NAMES, SAME_FILE_NAME
from wiener_api import runners
from wiener_api.runners.store import MemoryStore, StoreError
from wiener_places import PLACES, OnAws, Place, programs

pytestmark = pytest.mark.skipif(os.system("command -v rsync > /dev/null") != 0,
                                reason="rsync is not installed")


@pytest.fixture(params=PLACES, ids=lambda place: place.name)
def place(request, tmp_path, monkeypatch) -> Place:
    (tmp_path / "data").mkdir()
    programs(tmp_path, monkeypatch)
    return request.param(tmp_path)


def _file(tmp_path: Path, name: str, says: str | None = None) -> str:
    path = tmp_path / "data" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(says if says is not None else f"the bytes of {name}")
    return str(path)


def _rows(place: Place, read: dict) -> list[dict]:
    return list(csv.DictReader(io.StringIO(place.read(read["input"]).decode())))


def test_every_kind_of_runner_is_held_to_this_contract():
    assert {place.kind for place in PLACES} == {runners.LOCAL, *runners.KINDS}, (
        "add the new kind to wiener_places.PLACES")


def test_samples_whose_files_share_a_name_read_their_own(place, tmp_path):
    read = place.send({"input": [{"sample": s, "reads_1": _file(tmp_path, name)}
                                 for s, name in SAME_FILE_NAME.items()]})
    assert {row["sample"]: place.read(row["reads_1"]).decode() for row in _rows(place, read)} == {
        s: f"the bytes of {name}" for s, name in SAME_FILE_NAME.items()}


def test_awkward_data_arrives_whole(place, tmp_path):
    """Odd characters in the files' own names, as the data folders hold them."""
    odd = ["my reads.fq", "it's.fq", 'say "hi".fq', "a$(id -u).fq", "`x`.fq", "a;b&c.fq",
           "análise_ß.fq", "#1.fq", "-rf.fq", "a*b?.fq", "[ab].fq", "{a,b}.fq", "100%.fq"]
    rows = [{"sample": key, "reads_1": _file(tmp_path, f"{n}/{name}", f"{key}:{name}")}
            for n, (key, name) in enumerate(zip(keys(NAMES[:len(odd)]), odd, strict=True))]
    read = place.send({"input": rows, "fasta": _file(tmp_path, "ref/my genome.fa", "ACGT")})
    got = [place.read(row["reads_1"]).decode() for row in _rows(place, read)]
    assert got == [f"{row['sample']}:{name}" for row, name in zip(rows, odd, strict=True)]
    assert place.read(read["fasta"]) == b"ACGT"


def test_a_saved_direct_pipeline_finds_each_samples_pair(place, tmp_path):
    """D9: on a cluster the files were copied under their old names, so it found none."""
    stage = [{"sample": s, "files": [_file(tmp_path, f"{s}/x.fq.gz", f"{s} one"),
                                     _file(tmp_path, f"{s}/y.fq.gz", f"{s} two")]}
             for s in ("S1", "S10")]
    folder, _, pattern = place.send({"input": {"stage": stage}})["input"].rpartition("/")
    assert pattern == "*_R{1,2}.*"
    found = {at.rsplit("/", 1)[1]: place.read(at).decode() for at in place.matching(folder)}
    assert found == {"S1_R1.fq.gz": "S1 one", "S1_R2.fq.gz": "S1 two",
                     "S10_R1.fq.gz": "S10 one", "S10_R2.fq.gz": "S10 two"}


def test_references_of_one_name_are_told_apart(place, tmp_path):
    read = place.send({"fasta": _file(tmp_path, "human/ref.fa"), "gtf": _file(tmp_path, "m/ref.fa"),
                       "extra": "", "min": 20})
    assert place.read(read["fasta"]) == b"the bytes of human/ref.fa"
    assert place.read(read["gtf"]) == b"the bytes of m/ref.fa"
    assert (read["extra"], read["min"]) == ("", 20)


def test_a_linked_file_is_the_file(place, tmp_path):
    """What is sent is where the link leads, under the link's own name where it is copied."""
    real = _file(tmp_path, "store/L7_0001.fq", "patient A")
    (tmp_path / "data" / "patientA.fq").symlink_to(real)
    known = DataFile(at=real, name="patientA.fq")
    read = place.send({"input": [{"sample": "patientA", "reads_1": real}]}, [known])
    assert place.read(_rows(place, read)[0]["reads_1"]) == b"patient A"


def test_an_upload_that_arrives_short_is_an_error(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    sent = OnAws(tmp_path)
    monkeypatch.setattr(MemoryStore, "put", lambda self, path, key: self.objects.update(
        {key: Path(path).read_bytes()[:-1]}))
    with pytest.raises(StoreError, match="did not arrive whole: 15 of 16"):
        sent.send({"fasta": _file(tmp_path, "ref.fa", "x" * 16)})
