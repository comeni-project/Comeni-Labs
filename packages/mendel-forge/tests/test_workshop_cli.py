"""`comeni-forge` (forge plan for #524, slice 2): the CLI over the pieces' facade, the same one
the MCP tools and the forge's agent use."""

import json

import pytest
from mendel_forge.workshop import cli
from support.paths import ROOT

REGISTRY = ROOT / "registry"
BED = ["new", "format", "--id", "bed", "--version", "0.1.0", "--reads", "regions.bed",
       "--extensions", ".bed", "--record", "contig"]


def _run(capsys, *argv):
    code = cli.main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def here(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.bed").write_bytes(b"chr1\t0\t10\n")
    return tmp_path


def test_kinds_json_lists_the_four_registered(capsys):
    code, out = _run(capsys, "kinds")
    assert code == 0 and [k["name"] for k in out] == ["code_measurer", "codec", "format", "tool"]


def test_new_then_verify_lists_the_todos(capsys, here):
    code, made = _run(capsys, *BED, "--sample", "a.bed", "--dest", "bed")
    assert code == 0 and "format.yml" in made["paths"] and "piece/fixtures/a/a.bed" in made["paths"]
    assert (here / "bed" / "piece" / "bed.py").is_file()
    code, verified = _run(capsys, "verify", "bed", "--registry", str(REGISTRY))
    assert code == 0 and len(verified["todos"]) == 2 and verified["problems"] == []
    assert all(t.startswith("piece/bed.py:") for t in verified["todos"])
    assert verified["proven"] is False


def test_verify_strict_exits_1_on_a_scaffold(capsys, here):
    _run(capsys, *BED, "--dest", "bed")
    code, verified = _run(capsys, "verify", "bed", "--strict", "--registry", str(REGISTRY))
    assert code == 1 and {p["code"] for p in verified["problems"]} == {"MF0539"}


def test_new_into_a_folder_with_files_shows_a_diff_and_writes_nothing(capsys, here):
    _run(capsys, *BED, "--dest", "bed")
    (here / "bed" / "piece" / "bed.py").write_text("# written by hand\n")
    code, out = _run(capsys, *BED, "--dest", "bed")
    assert code == 2 and "MF0541" in out["refused"]
    code, out = _run(capsys, *BED, "--dest", "bed", "--diff")
    assert code == 0 and "-# written by hand" in out["diff"]
    assert (here / "bed" / "piece" / "bed.py").read_text() == "# written by hand\n"


@pytest.mark.parametrize("dest", ["../outside", "/tmp/elsewhere"])
def test_a_dest_outside_the_folder_is_MF0541(capsys, here, dest):
    code, out = _run(capsys, *BED, "--dest", dest)
    assert code == 2 and "MF0541" in out["refused"]


def test_a_dest_through_a_symlink_is_MF0541(capsys, here, tmp_path_factory):
    (here / "link").symlink_to(tmp_path_factory.mktemp("away"))
    code, out = _run(capsys, *BED, "--dest", "link/bed")
    assert code == 2 and "MF0541" in out["refused"]


def test_chains_of_a_contig_format_name_n50_and_contigs(capsys, here):
    _run(capsys, *BED, "--dest", "bed")
    code, out = _run(capsys, "chains", "bed", "--registry", str(REGISTRY))
    assert code == 0 and {"code_measurer:n50", "code_measurer:contigs"} <= set(out["chains"])


def test_a_proven_piece_verifies_clean(capsys):
    folder = REGISTRY / "measurers" / "formats" / "fasta"
    code, out = _run(capsys, "verify", str(folder), "--strict", "--registry", str(REGISTRY))
    assert code == 0 and out["problems"] == [] and out["proven"] is True


def test_record_writes_a_missing_expected_report_once_and_asks_to_read_it(capsys, tmp_path):
    import shutil
    folder = tmp_path / "fasta"
    shutil.copytree(REGISTRY / "measurers" / "formats" / "fasta", folder,
                    ignore=shutil.ignore_patterns("__pycache__"))
    expected = folder / "piece" / "fixtures" / "multiline" / "expected.json"
    held = expected.read_text()
    expected.unlink()
    code, out = _run(capsys, "verify", str(folder), "--record", "--registry", str(REGISTRY))
    assert code == 0 and expected.read_text() == held
    assert any("multiline/expected.json" in t for t in out["todos"])
    expected.write_text('{"facts": {}}\n')
    code, out = _run(capsys, "verify", str(folder), "--record", "--registry", str(REGISTRY))
    assert code == 1 and expected.read_text() == '{"facts": {}}\n'


# --- The final review's findings (slice 2) -----------------------------------------------------

NOTHING = '''"""reads nothing"""


def confirms(first: bytes) -> bool:
    return False


def records(stream):
    raise ValueError("never")
'''


def test_a_format_that_reads_nothing_is_not_proven(capsys, here):
    _run(capsys, *BED, "--sample", "a.bed", "--dest", "bed")
    (here / "bed" / "piece" / "bed.py").write_text(NOTHING)
    code, out = _run(capsys, "verify", "bed", "--record", "--registry", str(REGISTRY))
    assert code == 1 and out["proven"] is False
    assert any(p["code"] == "MF0540" and "refused" in p["says"] for p in out["problems"])
    assert not (here / "bed" / "piece" / "fixtures" / "a" / "expected.json").exists()
    (here / "bed" / "piece" / "fixtures" / "a" / "expected.json").write_text(
        '{"facts": {}, "unreadable": "a.bed is named like bed, but does not start like one"}\n')
    code, out = _run(capsys, "verify", "bed", "--registry", str(REGISTRY))
    assert code == 1 and any("no case it reads" in p["says"] for p in out["problems"])


def test_an_entry_named_like_a_test_is_still_held_to_the_allowlist(capsys, here):
    _run(capsys, *BED, "--dest", "bed")
    declaration = here / "bed" / "format.yml"
    declaration.write_text(declaration.read_text().replace("piece/bed.py", "piece/test_impl.py"))
    (here / "bed" / "piece" / "test_impl.py").write_text(
        "import socket\n\n\ndef test_x():\n    pass\n")
    code, out = _run(capsys, "verify", "bed", "--registry", str(REGISTRY))
    assert code == 1 and any("socket" in p["says"] or "test" in p["says"]
                             for p in out["problems"] if p["code"] == "MF0539")


@pytest.mark.parametrize(("setup", "expected"), [
    ("bad_yaml", 2), ("two_yml", 1), ("golden_without_value", 1)])
def test_malformed_pieces_answer_in_json_with_the_documented_exit(capsys, here, setup, expected):
    import shutil
    if setup == "golden_without_value":
        folder = here / "n50"
        shutil.copytree(REGISTRY / "measurers" / "measures" / "n50", folder,
                        ignore=shutil.ignore_patterns("__pycache__"))
        (folder / "piece" / "golden.yml").write_text("- {format: fasta, case: multiline}\n")
    else:
        _run(capsys, *BED, "--dest", "bed")
        folder = here / "bed"
        if setup == "bad_yaml":
            (folder / "format.yml").write_text("id: [unclosed\n")
        else:
            (folder / "other.yml").write_text("x: 1\n")
            (folder / "piece" / "bed.py").write_text(
                (REGISTRY / "measurers" / "formats" / "fasta" / "piece" / "fasta.py").read_text())
    code, out = _run(capsys, "verify", str(folder.name), "--registry", str(REGISTRY))
    assert code == expected and isinstance(out, dict)


def test_a_magic_that_is_not_hex_is_refused(capsys, here):
    code, out = _run(capsys, "new", "codec", "--id", "zz", "--extensions", ".zz",
                     "--magic", "nothex")
    assert code == 2 and "MF0539" in out["refused"]


def test_a_usage_error_answers_in_json_under_json(capsys):
    code = cli.main(["new", "nonsense", "--json"])
    assert code == 2 and "refused" in json.loads(capsys.readouterr().out)


def test_a_codec_whose_samples_open_into_no_format_is_not_proven(tmp_path):
    import gzip
    import shutil

    from mendel_forge.pieces import PieceRef
    folder = tmp_path / "gzip"
    shutil.copytree(REGISTRY / "measurers" / "codecs" / "gzip", folder,
                    ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "piece" / "fixtures" / "s").mkdir(parents=True)
    (folder / "piece" / "fixtures" / "s" / "s.unk.gz").write_bytes(gzip.compress(b"x\n"))
    problems = prove(PieceRef(kind="codec", id="gzip"), folder, REGISTRY)
    assert [p.code for p in problems] == ["MF0540"]


def test_new_has_no_person_sample_flag_yet(capsys, here):
    code = cli.main([*BED, "--person-sample", "--json"])
    assert code == 2
    assert not (here / "bed").exists()


def test_propose_sends_the_pieces_files_as_items(capsys, here, monkeypatch):
    _run(capsys, *BED, "--dest", "bed")
    sent = []
    monkeypatch.setattr(cli, "_post", lambda url, body: sent.append((url, body)) or {
        "id": "p1", "pieces": [{"kind": "format", "id": "bed"}]})
    code, out = _run(capsys, "propose", "bed", "--to", "http://localhost:8000")
    assert code == 0 and out["id"] == "p1"
    [(url, body)] = sent
    assert url == "http://localhost:8000/api/forge/proposals"
    assert body["piece"] == "format" and body["id"] == "bed" and body["kind"] == "import"
    assert "declaration" in body["items"] and "code:bed.py" in body["items"]


def prove(ref, folder, registry):
    """The piece's proof (`PROOFS`), as the workshop asks it."""
    from mendel_forge.workshop.proofs import PROOFS

    return PROOFS[ref.kind].prove(ref, folder, registry)


def prove_on(ref, folder, registry, label, data):
    from mendel_forge.workshop.proofs import PROOFS

    return PROOFS[ref.kind].prove_on(ref, folder, registry, label, data)
