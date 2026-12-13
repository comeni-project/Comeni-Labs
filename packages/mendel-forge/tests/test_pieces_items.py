"""A measuring piece's files as a proposal's items, and back (forge plan for #524, slice 3)."""

import pytest
from mendel_forge.pieces import kind_of
from mendel_forge.proposals.draft import Actor, Command, ContractDraft, Move, Refused, Status
from support.paths import ROOT

FASTA = ROOT / "registry" / "measurers" / "formats" / "fasta"


def _files(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def test_a_registry_format_round_trips_through_its_items():
    fmt = kind_of("format")
    files = _files(FASTA)
    items = fmt.items(files)
    assert "id: fasta" in items["declaration"]
    assert items["code:fasta.py"] == files["piece/fasta.py"].decode()
    assert "tests:test_fasta.py" in items and "expected:multiline" in items
    back = fmt.files(items)
    assert {"format.yml", "piece/fasta.py", "piece/test_fasta.py",
            "piece/fixtures/multiline/expected.json"} <= set(back)
    for path in ("piece/fasta.py", "piece/test_fasta.py",
                 "piece/fixtures/multiline/expected.json"):
        assert back[path] == files[path]
    assert back["format.yml"] == files["format.yml"]
    assert set(back) <= set(files), "nothing is made up"
    assert not any("fixtures" in k and not k.endswith("expected.json") for k in back), \
        "fixtures are not items"


@pytest.mark.parametrize("key", ["code:../x.py", "code:.hidden", "code:a/b.py"])
def test_an_item_name_cannot_leave_the_folder(key):
    with pytest.raises(Refused, match="MF0506"):
        ContractDraft(kind="format").apply(Command(move=Move.DRAFT, actor=Actor.AI, item=key,
                                                   value="x"))


def test_a_changed_declaration_reopens_the_code():
    draft = ContractDraft(kind="format")
    for key, value in (("declaration", "id: x\n"), ("code:x.py", "pass")):
        draft = draft.apply(Command(move=Move.WRITE, actor=Actor.PERSON, item=key, value=value))
    draft = draft.apply(Command(move=Move.CHANGE, actor=Actor.PERSON, item="declaration",
                                value="id: y\n", expected=1))
    assert draft.items["code:x.py"].status is Status.REOPENED


@pytest.mark.parametrize("folder", sorted(
    p for kind in ("codecs", "formats", "measures")
    for p in (ROOT / "registry" / "measurers" / kind).iterdir()
    if p.is_dir() and p.name != "__pycache__"), ids=lambda p: p.name)
def test_every_registry_piece_has_valid_item_keys(folder):
    """A recreate of any registry piece must seed: each key it makes is one its grammar takes."""
    declaration = next(folder.glob("*.yml")).name
    kind = {"codec.yml": "codec", "format.yml": "format", "measurer.yml": "code_measurer"}[
        declaration]
    if kind == "code_measurer" and "by: tool" in (folder / declaration).read_text():
        pytest.skip("a tool measurer is not drafted here yet")
    items = kind_of(kind).items(_files(folder))
    assert items and all(kind_of(kind).grammar.key.match(k) for k in items), sorted(items)
