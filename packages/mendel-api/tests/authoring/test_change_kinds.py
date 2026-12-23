# ruff: noqa: E501 — the recorded sentences are kept one change per line, as recorded.
"""One class per change kind (audit 4, X9): `changes.check`, `retracts_something`, `apply` and
`describe` each walked the seventeen kinds in an if-chain of their own, with a different silent
default, and a pin's retraction was tested two ways."""

from typing import get_args

import pytest
from comeni_core.goal.asked import Site
from mendel_api.services import changes, decisions, drafts
from mendel_api.services.change_kinds import CHANGES, HANDLERS
from mendel_api_tests.database import reachable
from mendel_authoring.payloads import ChangeKind, DecisionChange

STAR = "nf-core/star/align@2.7.11b"
SORT = "nf-core/samtools/sort@1.24"
COUNTS = "nf-core/subread/featurecounts@2.1.1"
QUAST = "nf-core/quast@5.3.0"

DESCRIBED = [  # recorded from `changes.describe` before the change kinds were classes
    ({"kind": "want", "subject": "alignment.bam"}, "you want the aligned reads (BAM)"),
    ({"kind": "want", "retract": True, "subject": "alignment.bam"}, "no longer wanting the aligned reads (BAM)"),
    ({"kind": "input", "subject": "genome.fasta", "value": True}, "you have the reference genome (FASTA)"),
    ({"kind": "input", "subject": "genome.fasta", "value": False}, "you don't have the reference genome (FASTA)"),
    ({"kind": "input", "retract": True, "subject": "genome.fasta"}, "forgot that you have the reference genome (FASTA)"),
    ({"kind": "measurement", "subject": "read_length", "value": 100}, "read length is 100"),
    ({"kind": "measurement", "retract": True, "subject": "read_length"}, "forgot the read length"),
    ({"kind": "require", "states": ["sorted"], "subject": "alignment.bam"}, "the aligned reads (BAM) must be sorted"),
    ({"kind": "pin", "subject": "alignment.bam", "value": "nf-core/star/align@2.7.11b"}, "nf-core/star/align@2.7.11b makes the aligned reads (BAM)"),
    ({"kind": "pin", "retract": True, "subject": "alignment.bam"}, "released the tool choice for alignment.bam"),
    ({"kind": "producer", "subject": "alignment.bam"}, "released the tool choice for alignment.bam"),
    ({"kind": "parameter", "subject": "star_twopass", "value": True}, "star_twopass is True"),
    ({"kind": "parameter", "retract": True, "subject": "star_twopass"}, "cleared star_twopass"),
    ({"kind": "asked", "subject": "also a coverage track"}, "not offered here: \"also a coverage track\""),
    ({"kind": "retain", "subject": "strandedness"}, "kept your selected answer for strandedness"),
    ({"kind": "observation", "observation_id": "3", "subject": "strandedness"}, "selected the evidence for strandedness"),
    ({"kind": "role", "subject": "bam_sorting"}, "no bam sorting here"),
    ({"kind": "role", "retract": True, "subject": "bam_sorting"}, "bam sorting back on"),
    ({"kind": "exclude", "subject": "alignment.bam", "value": "nf-core/star/align@2.7.11b"}, "not STAR_ALIGN for the aligned reads (BAM)"),
    ({"kind": "exclude", "retract": True, "subject": "alignment.bam", "value": "nf-core/star/align@2.7.11b"}, "STAR_ALIGN allowed again"),
    ({"kind": "source", "subject": "nf-core/subread/featurecounts@2.1.1|bam", "value": "nf-core/samtools/sort@1.24"}, "SUBREAD_FEATURECOUNTS reads its bam from SAMTOOLS_SORT"),
    ({"kind": "source", "retract": True, "subject": "nf-core/subread/featurecounts@2.1.1|bam"}, "SUBREAD_FEATURECOUNTS's bam back to the engine's choice"),
    ({"kind": "optional_input", "subject": "nf-core/quast@5.3.0|gff", "value": "optional"}, "QUAST may read a gff"),
    ({"kind": "optional_input", "subject": "nf-core/quast@5.3.0|gff", "value": "off"}, "QUAST without a gff"),
    ({"kind": "optional_input", "subject": "nf-core/quast@5.3.0|gff", "value": "required"}, "QUAST reads a gff in every run"),
    ({"kind": "optional_input", "retract": True, "subject": "nf-core/quast@5.3.0|gff"}, "QUAST's gff back to off"),
    ({"kind": "units", "subject": "reads.fastq", "value": True}, "a sample may span several rows of reads.fastq"),
    ({"kind": "units", "subject": "reads.fastq", "value": False}, "each sample is one row of reads.fastq"),
    ({"kind": "whole", "subject": "nf-core/star/align@2.7.11b"}, "STAR_ALIGN runs on each sample whole"),
    ({"kind": "whole", "retract": True, "subject": "nf-core/star/align@2.7.11b"}, "STAR_ALIGN runs on parts of each sample"),
    ({"kind": "tables", "subject": "genome.fasta", "value": True}, "genome.fasta is a table of several items"),
    ({"kind": "tables", "subject": "genome.fasta", "value": False}, "genome.fasta is one item"),
]


def test_every_change_kind_has_one_handler():
    assert set(CHANGES) == set(get_args(ChangeKind))
    claimed = [k for h in HANDLERS for k in h.kinds]
    assert len(claimed) == len(set(claimed))


@pytest.mark.parametrize(("change", "said"), DESCRIBED)
def test_describe_is_unchanged(change, said):
    assert changes.describe(DecisionChange(**change)) == said


@pytest.mark.skipif(not reachable(), reason="needs throwaway Postgres")
def test_pin_retraction_matches_type_and_states():
    """A pin is kept per type *and* states: retracting it for other states retracts nothing,
    as `apply` already said, where `retracts_something` looked at the type alone."""
    draft = drafts.create("pin states", "ana")
    decisions.pin_producer(draft, Site(type_id="alignment.bam", states=frozenset({"sorted"})),
                           SORT, who="ana")
    sorted_ = DecisionChange(kind="pin", subject="alignment.bam", states=["sorted"], retract=True)
    other = DecisionChange(kind="pin", subject="alignment.bam", retract=True)
    assert changes.retracts_something(draft, sorted_)
    assert not changes.retracts_something(draft, other)
    assert not changes.apply(draft, other, who="ana")
    assert changes.apply(draft, sorted_, who="ana")
