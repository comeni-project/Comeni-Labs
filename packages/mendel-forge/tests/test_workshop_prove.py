"""Proving a piece on its golden examples (forge plan for #524, slice 2): real files, run in the
inspection's own sandboxed process, compared with what the piece says it gives."""

import gzip
import shutil

import pytest
from mendel_forge.pieces import PieceRef
from support.paths import ROOT

REGISTRY = ROOT / "registry"
MEASURERS = REGISTRY / "measurers"


def _copy(tmp_path, kind_folder, ident):
    folder = tmp_path / ident
    shutil.copytree(MEASURERS / kind_folder / ident, folder,
                    ignore=shutil.ignore_patterns("__pycache__"))
    return folder


def test_a_copied_fasta_format_proves(tmp_path):
    folder = _copy(tmp_path, "formats", "fasta")
    assert prove(PieceRef(kind="format", id="fasta"), folder, REGISTRY) == []


def test_a_wrong_expected_report_is_MF0540(tmp_path):
    folder = _copy(tmp_path, "formats", "fasta")
    case = next(p for p in sorted((folder / "piece" / "fixtures").iterdir())
                if (p / "expected.json").is_file() and "unreadable" not in
                (p / "expected.json").read_text())
    (case / "expected.json").write_text('{"facts": {}}\n')
    problems = prove(PieceRef(kind="format", id="fasta"), folder, REGISTRY)
    assert [p.code for p in problems] == ["MF0540"] and case.name in problems[0].says


def test_a_format_that_confirms_everything_is_caught_by_the_decoys(tmp_path):
    folder = _copy(tmp_path, "formats", "fasta")
    code = folder / "piece" / "fasta.py"
    signature = "def confirms(first: bytes) -> bool:"
    code.write_text(code.read_text().replace(signature, f"{signature}\n    return True"))
    problems = prove(PieceRef(kind="format", id="fasta"), folder, REGISTRY)
    assert problems and all(p.code == "MF0540" for p in problems)
    assert any("fastq/" in p.says and "decoy" in p.says for p in problems)


@pytest.mark.parametrize(("value", "holds"), [(30, True), (31, False)])
def test_a_code_measurers_golden_value_holds_or_is_MF0540(tmp_path, value, holds):
    folder = _copy(tmp_path, "measures", "n50")
    (folder / "piece" / "golden.yml").write_text(
        f"- {{format: fasta, case: multiline, value: {value}}}\n")
    problems = prove(PieceRef(kind="code_measurer", id="n50"), folder, REGISTRY)
    assert (problems == []) is holds
    if not holds:
        assert problems[0].code == "MF0540" and "31" in problems[0].says


def test_a_code_measurer_with_no_golden_example_is_MF0540(tmp_path):
    folder = _copy(tmp_path, "measures", "n50")
    problems = prove(PieceRef(kind="code_measurer", id="n50"), folder, REGISTRY)
    assert [p.code for p in problems] == ["MF0540"]


def test_the_gzip_codec_proves_on_a_gz_sample(tmp_path):
    folder = _copy(tmp_path, "codecs", "gzip")
    sample = folder / "piece" / "fixtures" / "few"
    sample.mkdir(parents=True)
    fq = MEASURERS / "formats" / "fastq" / "piece" / "fixtures" / "few" / "f.fq"
    (sample / "f.fq.gz").write_bytes(gzip.compress(fq.read_bytes()))
    assert prove(PieceRef(kind="codec", id="gzip"), folder, REGISTRY) == []
    (sample / "f.fq.gz").write_bytes(fq.read_bytes())
    assert [p.code for p in prove(PieceRef(kind="codec", id="gzip"), folder, REGISTRY)] \
        == ["MF0540"]


def test_the_proof_does_not_see_the_servers_environment(tmp_path, monkeypatch):
    """Final review (slice 3): a piece that reaches past the allowlist (`gzip.os`) still sees no
    secret of the process that proves it."""
    monkeypatch.setenv("FORGE_SECRET", "token")
    folder = _copy(tmp_path, "formats", "fasta")
    code = folder / "piece" / "fasta.py"
    signature = "def confirms(first: bytes) -> bool:"
    code.write_text("import gzip\n" + code.read_text().replace(
        signature, f"{signature}\n    if gzip.os.environ.get('FORGE_SECRET'):\n"
                   "        raise ValueError('it saw the secret')"))
    assert prove(PieceRef(kind="format", id="fasta"), folder, REGISTRY) == []


def test_a_codec_proves_on_a_persons_file_when_any_format_reads_it(tmp_path):
    """Final review (slice 4): a person's `.fq.gz` is opened and read by FASTQ, not failed for
    not being the registry's first format."""
    
    folder = _copy(tmp_path, "codecs", "gzip")
    fq = MEASURERS / "formats" / "fastq" / "piece" / "fixtures" / "few" / "f.fq"
    assert prove_on(PieceRef(kind="codec", id="gzip"), folder, REGISTRY, "your file x",
                    gzip.compress(fq.read_bytes())) == []


def test_a_crashed_inspection_is_not_a_read(tmp_path, monkeypatch):
    """Audit 4, X3: the runner died with nothing on stdout, and the forge took the empty answer
    for a report with no `unreadable` in it, so a format "read" a file it never got through."""
    import sys

    from mendel_forge.workshop import prove as prove_module
    
    monkeypatch.setattr(prove_module, "runner_command",
                        lambda memory: [sys.executable, "-c", "raise SystemExit(1)"])
    folder = _copy(tmp_path, "formats", "fasta")
    problems = prove_on(PieceRef(kind="format", id="fasta"), folder, REGISTRY, "your file x",
                        b">a\nACGT\n")
    assert [p.says for p in problems] == ["your file x: the piece did not read it"]


def prove(ref, folder, registry):
    """The piece's proof (`PROOFS`), as the workshop asks it."""
    from mendel_forge.workshop.proofs import PROOFS

    return PROOFS[ref.kind].prove(ref, folder, registry)


def prove_on(ref, folder, registry, label, data):
    from mendel_forge.workshop.proofs import PROOFS

    return PROOFS[ref.kind].prove_on(ref, folder, registry, label, data)
