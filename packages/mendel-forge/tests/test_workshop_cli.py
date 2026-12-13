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
