"""`DataFile`, `Sample` and `Dataset`: what an analysis reads, each with one identity.

**A name is a label.** A sample is its files, so what a person said of it (a condition, *leave it
out*) follows the files, whichever folders are ticked and whatever the sample is called. A file
carries a stamp, which changes when its bytes do, so a file that changed after it was measured is
seen before it is used.
"""

from collections.abc import Iterable
from typing import ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from comeni_core.data.fact import Fact
from comeni_core.data.key import SampleKey
from comeni_core.identity import Identified, Identity, Kind


def stamp(size: int, version: object) -> str:
    """A file's stamp from its size and what changes with its bytes: the time it was last written,
    or a bucket's ETag. **The one way to make one**, as Mendel measures and Wiener compares."""
    return f"{size}:{version}"


class DataFile(Identified):
    """One file, where it is, and which bytes it held when it was read."""

    kind: ClassVar[Kind] = Kind.FILE

    at: str
    """Where it really is: a path with every link followed, or a cloud URI. What is opened."""
    name: str
    """The name it was found under: a link's own, never its target's."""
    folder: str = ""
    """The folder it was found in."""
    size: int = 0
    stamp: str = ""
    """What changes when its bytes do: a size and change time here, a size and ETag in a bucket.
    Empty for a file read before 0.0.5, which is not compared."""


class Sample(Identified):
    """One sample: its files, read 1 first, and what is known of it."""

    kind: ClassVar[Kind] = Kind.SAMPLE
    not_identity: ClassVar[dict[str, str]] = {
        "name": "a label a person sees; it repeats and changes",
        "key": "made from the name, for tools",
        "outcome": "what reading it said",
        "type_id": "what reading it said",
        "facts": "what reading it said",
        "left_out": "what a person said of it",
        "measured_under": "when to read it again",
        "files.size": "a sequencing run repeated into the same file is the same sample",
        "files.stamp": "a sequencing run repeated into the same file is the same sample",
        "files.folder": "the same file, found another way",
    }

    files: list[DataFile] = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    key: SampleKey
    outcome: str = ""
    type_id: str | None = None
    facts: list[Fact] = []
    left_out: bool = False
    measured_under: str | None = None
    """The reuse key its facts were measured under (#570). Never shown."""

    @property
    def paths(self) -> list[str]:
        return [f.at for f in self.files]

    def value(self, measurement: str) -> object:
        return next((f.value for f in self.facts if f.measurement == measurement), None)


class Reference(BaseModel):
    """A file of the whole study, such as a genome, with its type."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    file: DataFile
    type_id: str
    origin: Literal["you", "ai"] = "you"
    reason: str | None = None
    facts: list[Fact] = []
    measured: bool = True
    """`False` for a cloud file added by hand (#653), until the scan has read it."""


class Dataset(Identified):
    """Everything an analysis reads, as it was when it was read."""

    kind: ClassVar[Kind] = Kind.DATASET
    not_identity: ClassVar[dict[str, str]] = {
        "samples.measured_under": "when to read it again, not what was read",
        "references.origin": "who chose the file changes nothing in it",
        "references.reason": "why the file was chosen changes nothing in it",
    }

    samples: list[Sample] = []
    references: list[Reference] = []
    labels: dict[str, dict[Identity, str]] = {}
    """A person's columns, such as condition: `{column: {sample: value}}`."""

    @model_validator(mode="after")
    def _tells_samples_apart(self) -> Self:
        if len({s.identity for s in self.samples}) != len(self.samples):
            raise ValueError("a dataset holds one sample twice")
        if len({s.key.lower() for s in self.samples}) != len(self.samples):
            raise ValueError("two samples of a dataset share a key")
        return self

    @property
    def kept(self) -> list[Sample]:
        """The samples in the analysis."""
        return [s for s in self.samples if not s.left_out]

    def sample(self, identity: str) -> Sample | None:
        return next((s for s in self.samples if s.identity == identity), None)

    def label(self, column: str, sample: Sample) -> str:
        return self.labels.get(column, {}).get(sample.identity, "").strip()

    @property
    def files(self) -> list[DataFile]:
        """Every file the analysis uses, each once: kept samples' and references'."""
        every = [f for s in self.kept for f in s.files] + [r.file for r in self.references]
        return list({f.at: f for f in every}.values())


def moved(before: Iterable[Sample], after: Iterable[Sample]) -> dict[Identity, Identity]:
    """Where each sample went when the files were paired another way: from the one it was to the one
    now holding its first file that still has a home. **A sample that is only absent has not
    moved**: its folder may be ticked again, and what was said of it is still about it."""
    after = list(after)
    still = {s.identity for s in after}
    holds = {f.at: s.identity for s in after for f in s.files}
    found: dict[Identity, Identity] = {}
    for sample in before:
        if sample.identity not in still:
            home = next((holds[f.at] for f in sample.files if f.at in holds), None)
            if home is not None:
                found[sample.identity] = home
    return found
