"""Each forge piece kind recognises its own declaration, and the workshop proves and scaffolds
each kind through one class (audit 4, X15): the provers, the CLI's spec and the service's
declaration checks each walked the kinds in a ladder."""

import pytest
from mendel_forge.pieces.kinds import KINDS, KindName, kind_of
from mendel_forge.workshop import cli
from mendel_forge.workshop.proofs import PROOFS

ARGV = {"codec": ["new", "codec", "--id", "gzip", "--extensions", ".gz, .bgz", "--magic", "1f8b"],
        "format": ["new", "format", "--id", "fasta", "--reads", "bytes", "--extensions",
                   ".fa .fasta", "--record", "contig"],
        "code_measurer": ["new", "code_measurer", "--id", "gc", "--measures", "gc_content",
                          "--record", "sequence"]}
SPECS = {  # recorded from `cli._spec` before the CLI shapes were classes
    "codec": {"id": "gzip", "version": "0.1.0", "extensions": [".gz", ".bgz"],
              "magic": ["1f8b"]},
    "format": {"id": "fasta", "version": "0.1.0", "reads": ["bytes"],
               "extensions": [".fa", ".fasta"], "record": "contig"},
    "code_measurer": {"id": "gc", "version": "0.1.0", "measures": "gc_content", "by": "code",
                      "record": "sequence", "runs": ["server"]},
}


def test_every_kind_has_a_proof():
    assert KINDS and set(PROOFS) == set(KINDS)


def test_every_creatable_kind_has_a_cli_shape():
    assert set(cli.CLI_SHAPES) | {KindName.TOOL} == set(KINDS)


@pytest.mark.parametrize("kind", sorted(SPECS))
def test_cli_specs_are_unchanged(kind):
    args = cli._parser().parse_args(ARGV[kind])
    assert cli.CLI_SHAPES[KindName(kind)].spec_from(args) == SPECS[kind]


def test_a_tool_measurer_is_not_a_code_measurer():
    measurer = kind_of(KindName.CODE_MEASURER)
    assert measurer.matches({"by": "code"}) and not measurer.matches({"by": "tool"})
