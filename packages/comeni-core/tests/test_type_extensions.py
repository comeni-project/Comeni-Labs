"""A type says which file endings it has, and a file is recognised by them (audit 4, X4): the
reference picker guessed from the last word of a type's id, so `.gff3` was never offered."""

from comeni_core.declared.vocabulary import TypeDeclaration, Vocabulary
from comeni_core.plan.tiers import Grain


def _vocabulary(*declarations: TypeDeclaration) -> Vocabulary:
    return Vocabulary(
        types={d.id: d.states for d in declarations},
        grains={d.id: d.grain for d in declarations},
        extensions={d.id: list(d.extensions) for d in declarations if d.extensions},
        stubs={d.id: d.stub or d.extensions[0] for d in declarations if d.stub or d.extensions})


VOCABULARY = _vocabulary(
    TypeDeclaration(id="annotation.gff", grain=Grain.STUDY, extensions=[".gff", ".gff3"]),
    TypeDeclaration(id="genome.fasta", grain=Grain.STUDY, extensions=[".fa", ".fasta", ".fna"]),
    TypeDeclaration(id="genome.fai", grain=Grain.STUDY, extensions=[".fai", ".fa.fai"]),
    TypeDeclaration(id="fastq.reads", extensions=[".fq", ".fastq"], stub=".fastq.gz"),
)


def test_a_file_is_the_type_its_ending_declares():
    assert VOCABULARY.types_named("genes.gff3") == ["annotation.gff"]
    assert VOCABULARY.types_named("ref.fa.gz", (".gz",)) == ["genome.fasta"]


def test_the_longest_ending_wins():
    assert VOCABULARY.types_named("genome.fa.fai") == ["genome.fai"]


def test_a_per_sample_type_is_no_reference():
    assert VOCABULARY.types_named("S1_R1.fastq") == []
    assert VOCABULARY.is_per_sample("fastq.reads") and not VOCABULARY.is_per_sample("genome.fai")


def test_a_stub_keeps_its_declared_ending():
    assert VOCABULARY.stubs["fastq.reads"] == ".fastq.gz"
    assert VOCABULARY.stubs["genome.fasta"] == ".fa"


def test_a_type_that_declares_none_is_guessed_from_its_id_until_the_registry_does():
    guessed = _vocabulary(TypeDeclaration(id="annotation.gtf", grain=Grain.STUDY))
    assert guessed.types_named("genes.gtf") == ["annotation.gtf"]
