"""Kinds of registry piece (forge plan for #524, slice 1): one interface for every kind, tool the
first; a piece is named by its kind and id."""

from pathlib import PurePosixPath

import pytest
from mendel_forge.pieces import FileType, KindName, PieceRef, kind_of
from mendel_forge.proposals.draft import Refused


def test_a_ref_round_trips_with_slashes_and_colons():
    ref = PieceRef.parse("tool:a/b:c")
    assert (ref.kind, ref.id) == (KindName.TOOL, "a/b:c")
    assert str(ref) == "tool:a/b:c" and PieceRef.parse(str(ref)) == ref


@pytest.mark.parametrize("text", ["weird:x", "tool:", "no-colon"])
def test_a_ref_that_names_no_kind_or_id_is_refused(text):
    with pytest.raises(Refused, match="MF0538"):
        PieceRef.parse(text)


def test_a_kind_not_built_yet_is_refused_with_MF0538():
    with pytest.raises(Refused, match="MF0538"):
        kind_of(KindName.TOOL_MEASURER)


def test_the_tool_kind_reads_its_signature_from_the_contract_items():
    signature = kind_of(KindName.TOOL).signature({
        "contract:input:reads": {"type_id": "reads.fastq"},
        "contract:output:bam": {"type_id": "alignment.bam"},
        "parameters:param:threads": {"type": "int"}})
    assert signature.consumes == (FileType(type_id="reads.fastq"),)
    assert signature.produces == (FileType(type_id="alignment.bam"),)


def test_the_tool_kind_places_under_tools_and_keeps_its_grammar():
    tool = kind_of(KindName.TOOL)
    assert tool.place(PieceRef(kind=KindName.TOOL, id="star/align")) == PurePosixPath(
        "tools/nf-core/star/align")
    assert tool.grammar.key.match("contract:input:reads")
    assert not tool.grammar.key.match("format:id")
