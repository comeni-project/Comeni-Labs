"""Static checks of a piece (forge plan for #524, slice 2): the registry's rules, before anything
runs it. Each problem is coded and carries its fix."""

from comeni_core.declared.inspection import FormatPiece
from mendel_forge.pieces import PieceRef, kind_of
from mendel_forge.pieces.checks import check

BED = FormatPiece(id="bed", version="0.1.0", reads=["regions.bed"], extensions=[".bed"],
                  record="contig", entry="piece/bed.py")
REF = PieceRef(kind="format", id="bed")
ROOT = "measurers/formats/bed"


def _files():
    return kind_of("format").scaffold(BED)


def test_a_fresh_scaffold_is_clean_but_not_strict():
    files = _files()
    assert check(REF, files, strict=False) == []
    strict = check(REF, files, strict=True)
    assert strict and {p.code for p in strict} == {"MF0539"}
    assert all("TODO(" in p.says for p in strict)


def test_an_import_past_the_allowlist_is_a_problem():
    files = _files()
    files[f"{ROOT}/piece/bed.py"] = b"import os\n" + files[f"{ROOT}/piece/bed.py"]
    [problem] = check(REF, files, strict=False)
    assert problem.code == "MF0539" and "os" in problem.says
    assert problem.where == f"{ROOT}/piece/bed.py"


def test_a_declaration_that_does_not_load_or_names_another_folder_is_a_problem():
    files = _files()
    files[f"{ROOT}/format.yml"] = files[f"{ROOT}/format.yml"].replace(b"id: bed", b"id: beds")
    assert any("folder" in p.says for p in check(REF, files, strict=False))
    files[f"{ROOT}/format.yml"] = b"declares: format\nid: bed\n"
    assert any("does not load" in p.says for p in check(REF, files, strict=False))


def test_a_missing_entry_or_test_is_a_problem():
    files = _files()
    del files[f"{ROOT}/piece/bed.py"]
    files[f"{ROOT}/piece/test_bed.py"] = b"# nothing\n"
    says = " ".join(p.says for p in check(REF, files, strict=False))
    assert "entry" in says and "no test" in says


def test_each_problem_carries_its_fix():
    problems = check(REF, _files(), strict=True)
    assert problems and all(p.fix for p in problems)
