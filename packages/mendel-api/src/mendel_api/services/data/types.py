"""What an analysis's data is made of (#511): the files found in its ticked folders, the samples
they pair into, and what was measured on each. **Paths live here and in a submitted run's
params, never in a pipeline** (invariant 15)."""

from typing import Literal

from comeni_core.data.dataset import DataFile, Reference, Sample
from comeni_core.data.fact import Fact
from pydantic import BaseModel

from mendel_api.services.data.rule import Check, Fix, Rule
from mendel_api.services.data.summary import Summary


class ListedFile(BaseModel):
    """One file in a ticked folder, as the scan stores it, and what it turned out to be."""

    file: DataFile
    sample: str | None = None
    """The identity of the sample it was paired into."""
    recognised: str | None = None
    """The data type measuring recognised it as; `None` when nothing read it."""
    used_as: Literal["reference", "candidate"] | None = None
    """What it is for when it is not a sample's: a reference, or a candidate for one (it sits in
    a folder named for references, so it is offered on Data → References, not made a sample)."""


class ScannedFile(BaseModel):
    """A listed file as the Files page shows it."""

    path: str
    name: str
    size: int
    sample: str | None = None
    """The name of the sample it was paired into."""
    recognised: str | None = None
    used_as: Literal["reference", "candidate"] | None = None
    left_out: bool = False
    """Its sample is left out of the analysis, so nothing uses it (#535)."""


class DataSample(BaseModel):
    """One sample as the Data pages show it: its files (paths, read 1 first) and what was measured
    on it. Choices and labels are sent back by `id`, which is its files; its name is only shown."""

    id: str
    name: str
    key: str
    """What the pipeline and its output files call it."""
    files: list[str]
    outcome: str
    type_id: str | None = None
    facts: list[Fact] = []
    left_out: bool = False

    @classmethod
    def of(cls, sample: Sample) -> "DataSample":
        return cls(id=sample.identity, files=sample.paths, **sample.model_dump(
            include={"name", "key", "outcome", "type_id", "facts", "left_out"}))


class Scan(BaseModel):
    state: Literal["idle", "scanning", "done", "failed"] = "idle"
    done: int = 0
    total: int = 0
    error: str | None = None
    examples: list[tuple[str, str, str | None]] = []
    """The first three files the rule fitted: file, sample, read."""
    finished_at: str | None = None
    """When the last scan that finished well did, so the page can say how fresh the data is. A scan
    that failed leaves it, and the samples, as they were."""
    read: list[str] | None = None
    """The folders that scan read. `None` before 0.0.5."""

    @property
    def running(self) -> bool:
        """A scan is reading the data now: wait for it before changing what it reads."""
        return self.state == "scanning"


class ReferenceView(BaseModel):
    """A study-wide file (a genome, an annotation) as the Data pages show it."""

    path: str
    name: str
    type_id: str
    origin: Literal["you", "ai"] = "you"
    reason: str | None = None
    facts: list[Fact] = []
    measured: bool = True

    @classmethod
    def of(cls, reference: Reference) -> "ReferenceView":
        return cls(path=reference.file.at, name=reference.file.name,
                   **reference.model_dump(exclude={"file"}))


class RuleResult(BaseModel):
    samples: int = 0
    unfit: int = 0
    examples: list[tuple[str, str, str | None]] = []


class AnalysisDataView(BaseModel):
    """An analysis's data as the Data pages read it: everything but the file list, which is paged
    (`files` is its count)."""

    draft_id: str
    folders: list[str] = []
    scan: Scan = Scan()
    samples: list[DataSample] = []
    files: int = 0
    revision: int = 0
    rule: Rule = Rule()
    rule_result: RuleResult = RuleResult()
    checks: list[Check] = []
    fixes: list[Fix] = []
    references: list[ReferenceView] = []
    columns: dict[str, dict[str, str]] = {}
    """A person's columns: `{column: {sample id: value}}`."""
    summary: Summary = Summary()


class FilesPage(BaseModel):
    files: list[ScannedFile]
    total: int
