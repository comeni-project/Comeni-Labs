"""The gap engine: what an analysis still needs, computed from the registry, not by a model."""

from mendel_api.authoring.types import FactKind, FactSource, KnownFact
from mendel_api.services import gaps as g
from mendel_api.services import registry


def _kinds(result):
    return [(gap.kind.value, gap.subject) for gap in result]


def test_gene_counts_needs_reads_a_genome_an_annotation_and_the_facts_rules_read():
    result = g.gaps(["counts.matrix"], [], registry.stack())
    got = _kinds(result)
    inputs = [s for k, s in got if k == "input"]
    measurements = [s for k, s in got if k == "measurement"]
    assert set(inputs) == {"fastq.reads", "genome.fasta", "annotation.gtf"}
    # Not strandedness since #338: only a tool reads it, and the tool's step asks.
    assert {"read_length", "paired"} <= set(measurements)
    # inputs first, then measurements
    assert got.index(("input", inputs[-1])) < got.index(("measurement", measurements[0]))


def test_a_fact_removes_its_gap_and_an_open_one_is_not_asked_again():
    facts = [
        KnownFact(kind=FactKind.INPUT, subject="genome.fasta", source=FactSource.PERSON_SAID),
        KnownFact(kind=FactKind.MEASUREMENT, subject="read_length", source=FactSource.OPEN),
    ]
    subjects = {gap.subject for gap in g.gaps(["counts.matrix"], facts, registry.stack())}
    assert "genome.fasta" not in subjects and "read_length" not in subjects
    assert "annotation.gtf" in subjects


def test_a_want_nothing_can_make_is_unreachable_not_an_empty_list():
    """Review focus 1: an empty list would send an unbuildable goal to the card."""
    result = g.gaps(["no.such.type"], [], registry.stack())
    assert result == g.Unreachable("no.such.type")


def _by_subject(result):
    return {gap.subject: gap for gap in result}


def test_an_input_names_every_candidate_step_that_reads_it():
    """Part I.1 §4: who reads an input, from the walk itself."""
    found = _by_subject(g.gaps(["counts.matrix"], [], registry.stack()))
    readers = found["annotation.gtf"].used_by
    assert readers, "nothing reads the annotation — the walk recorded nothing"
    assert len(readers) == len(set(readers))
    assert any("featurecounts" in c for c in readers)


def test_a_premise_measurement_names_the_rule_that_reads_it():
    found = _by_subject(g.gaps(["counts.matrix"], [], registry.stack()))
    decides = found["read_length"].decides
    assert [d.because for d in decides] == ["read length determines which aligner is appropriate"]
    assert decides[0].cite.startswith("Dobin et al. 2013")


def test_a_carried_measurement_names_the_steps_that_read_its_type():
    found = _by_subject(g.gaps(["counts.matrix"], [], registry.stack()))
    assert found["paired"].used_by == found["fastq.reads"].used_by
    assert found["paired"].decides == ()


def test_the_same_want_gives_the_same_context_in_the_same_order():
    first = g.gaps(["counts.matrix"], [], registry.stack())
    assert first == g.gaps(["counts.matrix"], [], registry.stack())


def test_a_measurement_two_rules_read_lists_both_in_table_order():
    """Review Focus 5."""
    stack = registry.stack()
    decision = next(d for d in stack.rules.decisions if d.because and "read length" in d.because)
    second = decision.model_copy(update={"because": "a second reason"})
    rules = stack.rules.model_copy(update={"decisions": [*stack.rules.decisions, second]})
    found = _by_subject(g.gaps(["counts.matrix"], [], stack.model_copy(update={"rules": rules})))
    assert [d.because for d in found["read_length"].decides] == [
        "read length determines which aligner is appropriate",
        "a second reason",
    ]


def test_a_fact_only_a_tool_reads_and_no_sample_measures_is_not_asked():
    """#338: strandedness is read by featureCounts and HISAT2 off the label, no rule reads it,
    and no inspector measures it. It is left unknown and each step that reads it stops for it."""
    subjects = [gap.subject for gap in g.gaps(["counts.matrix"], [], registry.stack())]
    assert "strandedness" not in subjects
    assert "read_length" in subjects  # a rule reads it
    assert "paired" in subjects  # a sample measures it


# ── a wanted state narrows who can make the want (issue 479) ────────────────────────────────

from mendel_api_tests.stacks import with_quast as _with_quast  # noqa: E402


def test_a_wanted_state_leaves_out_the_inputs_of_producers_it_rules_out(tmp_path):
    """#460 walk: QUAST's report asked for FASTQ reads, FastQC's input, and then stopped."""
    stack = _with_quast(tmp_path)
    have = [KnownFact(kind=FactKind.INPUT, subject="assembly.fasta", source=FactSource.PERSON_SAID)]
    assert "fastq.reads" in {gap.subject for gap in g.gaps(["qc.report"], have, stack)}, \
        "without the state FastQC still competes — this test would measure nothing"
    found = g.gaps(["qc.report"], have, stack, required={"qc.report": ["assembly"]})
    assert "fastq.reads" not in {gap.subject for gap in found}


def test_an_input_only_optional_ports_read_is_an_optional_gap(tmp_path):
    """Issue 481: QUAST's reference was asked as a need, and *I don't have one* stopped."""
    stack = _with_quast(tmp_path)
    have = [KnownFact(kind=FactKind.INPUT, subject="assembly.fasta", source=FactSource.PERSON_SAID)]
    found = _by_subject(g.gaps(["qc.report"], have, stack, required={"qc.report": ["assembly"]}))
    assert found, "nothing was asked — the walk measured nothing"
    assert found["genome.fasta"].optional and found["annotation.gff"].optional


def test_an_input_a_required_port_reads_is_not_optional():
    found = _by_subject(g.gaps(["counts.matrix"], [], registry.stack()))
    assert found["fastq.reads"].optional is False


def test_a_fact_a_setting_takes_is_a_fact_to_ask_for(tmp_path):
    """Rules v2 review: `then: {fact: …}` reads that fact (and what it is derived from), but
    only `when` keys were followed, so the builder never asked for genome_length."""
    from mendel_resolver import layers
    from support.paths import REGISTRY

    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "s.yml").write_text(
        "declares: rule\nversion: 1\n"
        "derives:\n  - {fact: s_level, kind: integer, source: genome_length,\n"
        "     transform: [{op: at_most, by: 2}], cite: a fixture}\n"
        "decisions:\n"
        "  - decides: {effect: param, of: quantification, name: min_mqs}\n"
        "    rows:\n      - {when: {}, then: {fact: s_level}, cite: a fixture}\n")
    stack = layers.load([REGISTRY, tmp_path])
    read = g._premise_measurements(stack)
    assert "genome_length" in read
    assert any(d.targets()[0].name == "min_mqs" for d in read["genome_length"])
