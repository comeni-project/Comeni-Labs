"""Files into samples, the same way for a scan and for a person's choice: one folder at a time, by
the reading rule, with the pairs that were made by hand."""

from collections.abc import Iterable, Sequence
from typing import NamedTuple

from comeni_core.data.dataset import DataFile
from comeni_core.data.fact import Fact

from mendel_api.services.data import rule, stored
from mendel_api.services.data.rule import Fix, Rule


class Planned(NamedTuple):
    """A sample before it is measured."""

    name: str
    files: list[DataFile]


class Grouping(NamedTuple):
    samples: list[Planned]
    unfit: list[DataFile]
    examples: list[tuple[str, str, str | None]]
    """The first three files the rule fitted: file, sample, read."""


def group(folders: Iterable[Sequence[DataFile]], reading: Rule, fixes: Iterable[Fix]) -> Grouping:
    """Every folder's files as samples, in order. One set of files is one sample, however many
    folders hold a link to it."""
    mates = {f.sample: f.file for f in fixes if f.kind == "use_file" and f.file}
    samples: list[Planned] = []
    unfit: list[DataFile] = []
    examples: list[tuple[str, str, str | None]] = []
    taken: set[str] = set()
    seen: set[tuple] = set()
    for files in folders:
        pairs = [(f.name, mates[alone]) for f in files if (alone := stored.lone(f)) in mates
                 ] if mates else []
        found = rule.group([f.name for f in files], reading, pairs, taken)
        examples += found.examples[:3 - len(examples)]
        unfit += [files[i] for i in found.unfit]
        for name, indexes in found.samples:
            chosen = [files[i] for i in indexes]
            which = tuple((f.at, f.name) for f in chosen)
            if which not in seen:
                seen.add(which)
                samples.append(Planned(name, chosen))
    return Grouping(samples, unfit, examples)


def facts(inspection) -> list[Fact]:
    """What an inspection measured, without what it could not."""
    return [Fact(measurement=f.measurement, value=f.value, coverage=f.coverage,
                 pieces=list(f.pieces)) for f in inspection.facts if f.undetermined is None]
