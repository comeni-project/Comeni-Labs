"""Wiener files each output by what it is (audit 4, X19): the browser called every file in a
folder an index, so a sample's BAM under `sample1/` was filed as one."""

import pytest
from wiener_api.outputs import OTHER, OUTPUT_KINDS, FactOutput, LogOutput, kind_of_file

TABLE = [
    ("sample1/Aligned.sortedByCoord.out.bam", "alignment"),
    ("sample1/quant.sf", "other"),
    ("multiqc_data/multiqc.log", "log"),
    ("sample1/counts.tsv", "table"),
    ("a.bam.bai", "index"),
    ("star_index/SA", "index"),
    ("salmon_index/pos.bin", "index"),
    ("x.measured.json", "fact"),
    ("ReadsPerGene.out.tab", "log"),
]


@pytest.mark.parametrize(("name", "kind"), TABLE)
def test_a_file_is_classified_by_its_name(name, kind):
    assert kind_of_file(name).kind == kind


def test_the_first_claimant_wins():
    from pathlib import PurePosixPath

    path = PurePosixPath("x.measured.json")
    fact, log = (next(k for k in OUTPUT_KINDS if isinstance(k, c)) for c in (FactOutput, LogOutput))
    assert fact.claims(path) and log.claims(path)
    assert OUTPUT_KINDS.index(fact) < OUTPUT_KINDS.index(log)
    assert kind_of_file("x.measured.json") is fact


def test_every_kind_is_served(client):
    served = client.get("/api/wiener/kinds").json()["outputs"]
    assert [o["kind"] for o in served] == [k.kind for k in (*OUTPUT_KINDS, OTHER)]
    assert all(o["label"] and o["plural"] for o in served)
