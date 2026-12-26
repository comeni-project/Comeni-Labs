"""A reference is offered by the extensions its type declares (audit 4, X4): the picker guessed
from the last word of the type id, so a `.gff3` annotation was never offered."""

import pytest
from mendel_api.db import session_scope
from mendel_api.models import AnalysisData
from mendel_api.services.data import references
from mendel_api.services.data import scan as scanning
from mendel_api_tests.building import clean as clean
from mendel_api_tests.data import draft, pairs, tick


def _offered(d: str) -> dict[str, list[str]]:
    with session_scope() as db:
        row = db.get(AnalysisData, d)
        return {c.name: c.types for c in references.candidates(row)}


@pytest.mark.xfail(strict=True, reason="needs registry v0.9.3, where types declare their "
                   "extensions (comeni-registry branch types-declare-extensions); remove then")
def test_a_gff3_annotation_is_offered(clean, client, root):
    d = draft(client)
    reads = pairs(root / "reads", "L01")
    ref = root / "reference"
    ref.mkdir()
    (ref / "genes.gff3").write_text("##gff-version 3\nchrI\tx\tgene\t1\t8\t.\t+\t.\tID=g1\n")
    (ref / "genome.fasta").write_text(">chrI\nACGTACGT\n")
    tick(client, d, reads, ref)
    scanning.scan(d, who="ana")
    offered = _offered(d)
    assert offered["genes.gff3"] == ["annotation.gff"]
    assert offered["genome.fasta"] == ["genome.fasta"]
    assert not any(name.startswith("L01") for name in offered), "reads are no reference"
