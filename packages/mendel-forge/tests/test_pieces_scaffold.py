"""The scaffold (forge plan for #524, slice 2): a spec and a real sample become a piece's files,
with numbered slots for the code a person or the agent writes."""

import pytest
import yaml
from comeni_core.declared.inspection import FormatPiece, Measurer
from mendel_compiler.registry_lint import piece_problems
from mendel_forge.pieces import Measurement, Records, Sample, kind_of
from mendel_forge.proposals.draft import Refused

BED = FormatPiece(id="bed", version="0.1.0", reads=["regions.bed"], extensions=[".bed"],
                  record="contig", entry="piece/bed.py")
SAMPLE = Sample(name="a.bed", data=b"chr1\t0\t10\n", origin="public")
ROOT = "measurers/formats/bed"


def test_a_format_scaffolds_its_declaration_code_tests_and_sample():
    files = kind_of("format").scaffold(BED, (SAMPLE,))
    assert sorted(files) == [f"{ROOT}/format.yml", f"{ROOT}/piece/bed.py",
                             f"{ROOT}/piece/fixtures/a/a.bed", f"{ROOT}/piece/test_bed.py"]
    declared = yaml.safe_load(files[f"{ROOT}/format.yml"])
    assert declared.pop("declares") == "format"
    assert FormatPiece.model_validate(declared) == BED
    assert files[f"{ROOT}/piece/fixtures/a/a.bed"] == SAMPLE.data


def test_the_slots_are_numbered_todos():
    code = kind_of("format").scaffold(BED)[f"{ROOT}/piece/bed.py"].decode()
    assert "TODO(1)" in code and "TODO(2)" in code
    assert piece_problems(code) == []


def test_each_measuring_kind_is_registered_with_its_signature():
    assert kind_of("format").signature(BED.model_dump()).produces == (Records(shape="contig"),)
    n50 = Measurer(id="n50", version="1.0.0", measures="n50", by="code", record="contig",
                   runs=["server"], entry="piece/n50.py")
    signature = kind_of("code_measurer").signature(n50.model_dump())
    assert signature.consumes == (Records(shape="contig"),)
    assert signature.produces == (Measurement(id="n50"),)
    assert sorted(kind_of("code_measurer").scaffold(n50)) == [
        "measurers/measures/n50/measurer.yml", "measurers/measures/n50/piece/golden.yml",
        "measurers/measures/n50/piece/n50.py", "measurers/measures/n50/piece/test_n50.py"]
    assert kind_of("codec").place(_ref("codec", "gzip")).as_posix() == "measurers/codecs/gzip"


def test_a_code_measurer_spec_must_be_by_code():
    by_tool = Measurer(id="gl", version="1.0.0", measures="genome_length", by="tool",
                       uses="nf-core/samtools/faidx", output="fai", runs=["pipeline"],
                       entry="piece/gl.py")
    with pytest.raises(Refused, match="MF0539"):
        kind_of("code_measurer").scaffold(by_tool)


def _ref(kind, ident):
    from mendel_forge.pieces import PieceRef
    return PieceRef(kind=kind, id=ident)


def test_a_persons_own_sample_is_never_written_into_the_piece():
    """A fixture is bound for the public registry; a person's own file is not (slice 4 keeps it
    apart, by digest, with its origin recorded)."""
    own = Sample(name="mine.bed", data=b"chr2\t0\t5\n", origin="person")
    assert not any("mine" in path for path in kind_of("format").scaffold(BED, (SAMPLE, own)))
