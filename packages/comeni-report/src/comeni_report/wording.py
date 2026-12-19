"""Every word the report uses for an internal idea, in one place.

**Translation happens here, never in a template.** A reader of the report is not in informatics:
they must not meet a tier number, a digest, a contract or a diagnostic code. Facts are built from
these words, so a template only lays out sentences that are already plain.

Who-words and the at-run words moved here from the decisions page (#619); tier words are the
served vocabulary (`TIER_VOCABULARY`).
"""

from comeni_core.plan.tiers import Tier, ValueSource

SOURCE_WORDS: dict[ValueSource, str] = {
    ValueSource.RESOLVER: "a rule",
    ValueSource.SAID: "you, when describing the analysis",
    ValueSource.HUMAN: "a person",
    ValueSource.MODEL: "the AI",
    ValueSource.MEASURED: "measured from the data",
    ValueSource.DERIVED: "read from the inputs",
}
"""Who supplied a value, in a reader's words."""

IN_THE_RUN = "Decided in the run"
"""A setting a rule sets while the pipeline runs, from a fact the run measures (#625). Not
*Measured*: before the run nothing has been measured, so the rule has matched nothing yet."""

IN_THE_RUN_WHAT = ("a rule sets it while the pipeline runs, from a fact the run measures — "
                   "check the rule and what it reads")

NOBODY = "nobody yet"
"""Who chose what no rule covered (#625): a placeholder no one has judged is no one's choice."""

FOOTER = ("Curated tools are reference material for a laboratory to validate. This pipeline is "
          "not a validated clinical test.")

# The groups of "Our choices", in reading order: who decided, in a reader's words.
FORCED = "Forced by your inputs"
STANDARD = "Standard practice"
MEASURED = "Measured from your data"
YOU = "You chose"
AI = "The AI suggested — please check"
UNDECIDED = "Still undecided"
GROUPS: tuple[str, ...] = (AI, UNDECIDED, YOU, MEASURED, IN_THE_RUN, STANDARD, FORCED)
"""What needs a reader's attention first, then what was settled for them."""

GROUP_WHAT: dict[str, str] = {
    FORCED: "no choice existed: your inputs settle it",
    STANDARD: "a documented default, so nobody had to judge",
    MEASURED: "a rule matched a fact measured from your data; check the fact it read",
    YOU: "you, or another person, set it",
    AI: "the AI chose it, with the reason it gave; a person should check it",
    UNDECIDED: "no rule covered it and nobody has judged it yet",
    IN_THE_RUN: IN_THE_RUN_WHAT,
}

_TIER_GROUP = {
    Tier.STRUCTURAL: FORCED,
    Tier.CONVENTION: STANDARD,
    Tier.DATA_PROFILED: MEASURED,
    Tier.AMBIGUOUS: UNDECIDED,
}


def group_of(tier: Tier, source: ValueSource) -> str:
    """Which group a choice is listed under: the AI and people first, then by tier."""
    if source is ValueSource.MODEL:
        return AI
    if source in (ValueSource.HUMAN, ValueSource.SAID):
        return YOU
    return _TIER_GROUP[tier]


FACT_WORDS: dict[str, str] = {
    "n_samples": "Number of samples",
    "paired": "Paired-end reads",
    "read_length": "Read length",
    "strandedness": "Strandedness",
    "organism": "Organism",
    "genome_length": "Genome length",
}
"""Plain labels for the facts most analyses state; any other id is spelled out from itself."""


def fact_label(measurement: str) -> str:
    """`read_length` → `Read length`."""
    return FACT_WORDS.get(measurement) or measurement.replace("_", " ").capitalize()


def plain_value(value) -> str:
    """A recorded value as a reader sees it."""
    if value is None:
        return "not set"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return ", ".join(plain_value(v) for v in value) or "none"
    return str(value)


GLOSSARY: dict[str, str] = {
    "Paired-end": "each sample was sequenced from both ends, giving two files of reads",
    "Container": "a packaged copy of a tool at a fixed version, so it runs the same anywhere",
    "Reused": "a step whose result was kept from an earlier run with the same inputs",
    "Sample sheet": "the table that lists each sample and its files when the pipeline runs",
}
"""Terms defined where they first appear."""
