"""Goals that differ in what the engine has to decide: the ones audit 1 sent through both routes
(2026-12-19). A test of what happens to a pipeline after it is built uses them all."""

from comeni_core.artifact.pipeline import AiPoint, AiProvenance
from mendel_resolver.goal import Goal

MODEL_THERE = AiProvenance(available=[AiPoint.PROMPT, AiPoint.TIER_4], used=[AiPoint.PROMPT])
"""A build that a model could take part in, which a goal holding the AI's values needs."""

READS, GTF, GENOME = "fastq.reads", "annotation.gtf", "genome.fasta"
KNOWN = {"n_samples": 5, "paired": True, "read_length": 150, "strandedness": "reverse"}
GENES = {"required_states": {"counts.matrix": ["gene_level"]}}
HISAT = "nf-core/hisat2/align@2.2.2"


def _goal(want: list[str], *, without: str = "", varies: str = "", have=(READS, GTF, GENOME),
          **constraints) -> Goal:
    facts = {k: v for k, v in KNOWN.items() if k not in (without, varies)}
    if varies:
        constraints["varies"] = [varies]
    return Goal.model_validate({
        "have": [{"type_id": t} for t in have], "want": want, "constraints": constraints,
        "profile": {"measurements": [{"measurement": m, "value": v, "source": "said"}
                                     for m, v in facts.items()]}})


def _counts(**kw) -> Goal:
    return _goal(["counts.matrix"], **GENES, **kw)


def _set(name: str, value, by: str = "person") -> dict:
    said = {"name": name, "value": value}
    return {"params": [said if by == "person" else {**said, "by": by, "because": "it fits"}]}


GOALS: dict[str, Goal] = {
    "everything known": _counts(),
    "strandedness unknown": _counts(without="strandedness"),
    "read length unknown": _counts(without="read_length"),
    "read length varies": _counts(varies="read_length"),
    "strandedness varies": _counts(varies="strandedness"),
    "pairing varies": _counts(varies="paired"),
    "a person's value": _counts(**_set("seq_platform", "ILLUMINA")),
    "the AI's value": _counts(**_set("seq_platform", "ILLUMINA", "model")),
    "the AI over a rule": _counts(**_set("sa_index_nbases", 9, "model")),
    "a person's tool": _counts(producers=[
        {"site": {"type_id": "alignment.bam", "states": []}, "contract": HISAT}]),
    "several rows a sample": _counts(units=[READS]),
    "a quality report": _goal(["qc.report"], have=(READS,)),
    "alignments only": _goal(["alignment.bam"]),
}
