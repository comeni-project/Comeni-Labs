"""An analysis's data between its table and its objects: the one place that reads or writes the
stored form, so everything else is handed a `Dataset` (audit 3, 2026-12-20).

**What a person said follows the files.** When files are paired another way, each label and choice
moves to the sample that now holds them (`comeni_core.data.dataset.moved`). One whose sample is only
absent, because its folder is unticked, is kept for when it comes back.
"""

from collections.abc import Iterable, Sequence

from comeni_core.data.dataset import DataFile, Dataset, Reference, Sample, moved
from comeni_core.data.key import keys

from mendel_api.models import AnalysisData
from mendel_api.services.data.rule import Fix, Rule
from mendel_api.services.data.types import ListedFile, Scan


def samples(stored: Iterable[dict] | None) -> list[Sample]:
    return [Sample.model_validate(s) for s in stored or []]


def references(stored: Iterable[dict] | None) -> list[Reference]:
    return [Reference.model_validate(r) for r in stored or []]


def fixes(stored: Iterable[dict] | None) -> list[Fix]:
    return [Fix.model_validate(f) for f in stored or []]


def files(row: AnalysisData) -> list[ListedFile]:
    return [ListedFile.model_validate(f) for f in row.files or []]


def reading(row: AnalysisData) -> Rule:
    return Rule.model_validate(row.rule) if row.rule else Rule()


def scan(row: AnalysisData) -> Scan:
    return Scan.model_validate(row.scan or {})


def dataset(row: AnalysisData | None) -> Dataset:
    """The data as it was last read, with what was said of the samples in it."""
    if row is None:
        return Dataset()
    found = samples(row.samples)
    here = {s.identity for s in found}
    return Dataset(samples=found, references=references(row.references), labels={
        column: {who: said for who, said in values.items() if who in here}
        for column, values in (row.columns or {}).items()})


def put_references(row: AnalysisData, found: Iterable[Reference]) -> None:
    row.references = [r.model_dump(mode="json") for r in found]


def put_files(row: AnalysisData, found: Iterable[ListedFile]) -> None:
    row.files = [f.model_dump(mode="json") for f in found]


def put_fixes(row: AnalysisData, found: Sequence[Fix]) -> None:
    """The choices, and the samples they leave out."""
    row.fixes = [f.model_dump() for f in found]
    out = {f.sample for f in found if f.kind == "leave_out"}
    row.samples = [s.model_copy(update={"left_out": s.identity in out}).model_dump(mode="json")
                   for s in samples(row.samples)]


def put_samples(row: AnalysisData, found: Sequence[Sample]) -> None:
    """The samples as they are now, keyed, with everything said of the old ones moved to them."""
    made = [s.model_copy(update={"key": key})
            for s, key in zip(found, keys([s.name for s in found]), strict=True)]
    to = moved(samples(row.samples), made)
    row.samples = [s.model_dump(mode="json") for s in made]
    put_fixes(row, list(dict.fromkeys(
        # A pairing names the lone sample it starts from, which is not there once it is applied.
        f if f.kind == "use_file" else f.model_copy(update={"sample": to.get(f.sample, f.sample)})
        for f in fixes(row.fixes))))
    row.columns = {column: _followed(values, to) for column, values in (row.columns or {}).items()}


def _followed(values: dict[str, str], to: dict) -> dict[str, str]:
    kept = {who: said for who, said in values.items() if who not in to}
    for who, said in values.items():
        if who in to and said:
            kept.setdefault(to[who], said)  # two halves joined: read 1's, unless it has its own
    return kept


def identity_of(files: Sequence[DataFile]) -> str:
    """The identity of the sample these files are, before it has a name or is measured."""
    return Sample(files=list(files), name="unnamed", key="unnamed").identity


def lone(file: DataFile) -> str:
    """The identity of the sample that is this file alone."""
    return identity_of([file])
