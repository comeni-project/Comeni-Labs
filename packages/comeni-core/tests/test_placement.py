"""Every file has a place of its own, whatever it and its sample are called."""

import pytest
from comeni_core.data.dataset import DataFile
from comeni_core.data.placement import Destination, Unplaceable, deliver, is_file, plan
from support.awkward import NAMES, SAME_FILE_NAME


class Shelf(Destination):
    """A destination that remembers which file was put in each place."""

    def __init__(self):
        self.held: dict[str, str] = {}

    def deliver(self, placed):
        assert placed.to.lower() not in {to.lower() for to in self.held}, placed
        self.held[placed.to] = placed.file.at
        return f"there/{placed.to}"


def _read(params, known=()):
    """The parameters as they are read, and which file is at each address."""
    shelf, placement = Shelf(), plan(params, known)
    read = placement.answered(deliver(placement, shelf))
    return read, {f"there/{to}": at for to, at in shelf.held.items()}


def test_two_samples_with_one_file_name_each_read_their_own():
    rows = [{"sample": name, "reads_1": f"/d/{path}"} for name, path in SAME_FILE_NAME.items()]
    read, held = _read({"input": rows})
    assert [held[row["reads_1"]] for row in read["input"]] == [row["reads_1"] for row in rows]


def test_every_awkward_name_reads_its_own_files():
    rows = [{"sample": name, "reads_1": f"/d/{n}/reads.fq", "reads_2": f"/d/{n}/b/reads.fq",
             "condition": name} for n, name in enumerate(NAMES)]
    read, held = _read({"input": rows})
    for row, want in zip(read["input"], rows, strict=True):
        assert (held[row["reads_1"]], held[row["reads_2"]]) == (want["reads_1"], want["reads_2"])
        assert (row["sample"], row["condition"]) == (want["sample"], want["condition"])
    assert all(".." not in to.split("/") for to in held)


def test_a_saved_direct_pipeline_pairs_files_by_their_samples_key():
    stage = [{"sample": "S1", "files": ["/d/x.fq.gz", "/d/y.fq.gz"]},
             {"sample": "S10", "files": ["/e/x.fq.gz", "/e/y.fq.gz"]}]
    read, held = _read({"input": {"stage": stage}})
    assert read == {"input": "there/input/*_R{1,2}.*"}
    assert held == {"there/input/S1_R1.fq.gz": "/d/x.fq.gz",
                    "there/input/S1_R2.fq.gz": "/d/y.fq.gz",
                    "there/input/S10_R1.fq.gz": "/e/x.fq.gz",
                    "there/input/S10_R2.fq.gz": "/e/y.fq.gz"}


def test_two_files_that_must_have_one_name_cannot_be_planned():
    with pytest.raises(Unplaceable, match="a_R1.fq"):
        plan({"input": {"stage": [{"sample": "a", "files": ["/d/1.fq", "/d/2.fq"]},
                                  {"sample": "a_R1", "files": ["/d/3.fq"]}]}})


def test_one_file_used_twice_is_delivered_once():
    read, held = _read({"input": [{"sample": "a", "x": "/d/f", "y": "/d/f"}], "ref": "/d/f",
                        "again": "/d/f"})
    assert read["input"][0]["x"] == read["input"][0]["y"] and read["ref"] == read["again"]
    assert list(held.values()) == ["/d/f", "/d/f"], "once for the sample, once for the study"


def test_a_file_goes_under_the_name_it_was_found_by():
    link = DataFile(at="/store/L7_0001.fq", name="patientA.fq")
    read, _ = _read({"input": [{"sample": "patientA", "reads": link.at}]}, [link])
    assert read["input"][0]["reads"] == "there/input/patientA/patientA.fq"


def test_references_that_differ_only_in_case_are_both_kept():
    read, held = _read({"fasta": "/a/ref.fa", "gtf": "/b/REF.fa", "min": 20, "extra": "",
                        "words": ["a", "b"], "pattern": {"pattern": "s3://b/x/*"}})
    assert (held[read["fasta"]], held[read["gtf"]]) == ("/a/ref.fa", "/b/REF.fa")
    assert (read["min"], read["extra"], read["words"], read["pattern"]) == (
        20, "", ["a", "b"], "s3://b/x/*")


@pytest.mark.parametrize("value,expected", [
    ("/d/x", True), ("s3://b/x", True), ("az://b/x", True), ("auto", False), ("a/b", False),
    ("", False), (3, False), (None, False)])
def test_what_names_a_file(value, expected):
    assert is_file(value) is expected
