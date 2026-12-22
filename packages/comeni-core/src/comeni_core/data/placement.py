"""`Placement`: where every file of a run or a download goes, decided once (audit 2, 2026-12-20).

Each runner and the download used to choose names for themselves, and two samples with a
`reads_R1.fastq.gz` each were given one place: the last was read for both. Here **a place belongs to
one file**, and a plan that gives it to two cannot be made. A `Destination` only delivers a planned
file and says where it is read from.
"""

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from pathlib import PurePosixPath
from typing import Any, NamedTuple

from pydantic import BaseModel, ConfigDict

from comeni_core.data.dataset import DataFile
from comeni_core.data.key import keys

SAMPLE = "sample"
"""The column of a samplesheet that says which sample a row is."""

CLOUD_SCHEMES = ("s3://", "az://")
"""The stores Comeni reads cloud objects from: each has a source class that speaks it."""

LOCAL_URL = "file://"


class PlaceClash(ValueError):
    """Two files would be given one place."""


class Local(NamedTuple):
    """A file on this machine, by its absolute path."""

    path: str


class Cloud(NamedTuple):
    """An object in a store Comeni reads (`CLOUD_SCHEMES`)."""

    uri: str


class Unplaceable(NamedTuple):
    """A value that names a file Comeni cannot place, and why."""

    text: str
    why: str


FileAt = Local | Cloud | Unplaceable


def file_at(value: object) -> FileAt | None:
    """What file a parameter or a samplesheet's cell names. **The one rule**, for admitting a run,
    placing its files and a download alike. `None` for a value that is no file at all: a word, a
    number, a media type (`text/plain`) or a plain relative name, which stays inside the run's own
    folder."""
    if not isinstance(value, str):
        return None
    if value.startswith(LOCAL_URL):
        path = value[len(LOCAL_URL):]
        return Local(path) if path.startswith("/") else Unplaceable(
            value, "a file:// address must give the full path, file:///…")
    if value.startswith(CLOUD_SCHEMES):
        return Cloud(value)
    if value.startswith("/"):
        return Local(value)
    if value.startswith("~"):
        return Unplaceable(value, "a home folder (~) is not a place a run reads from; give the "
                                  "full path")
    if "://" in value:
        scheme = value.split("://", 1)[0]
        return Unplaceable(value, f"{scheme}:// is not a store Comeni reads files from")
    if ".." in value.replace("\\", "/").split("/"):
        return Unplaceable(value, "a path that climbs out (..) is not a place a run reads from")
    return None


def params_files(params: Mapping[str, object]) -> list[FileAt]:
    """Every file a run's parameters name: in a value, a list, a samplesheet's cells, or the
    samples a saved direct pipeline stages (each of which is a file)."""
    return [found for value in params.values() for found in _files_in(value)]


def _files_in(value: object) -> list[FileAt]:
    if isinstance(value, dict) and isinstance(value.get("stage"), list):
        return [file_at(f) or Unplaceable(f, "a staged file must be given by its full path")
                for s in value["stage"] for f in s.get("files", []) if isinstance(f, str)]
    if isinstance(value, list):
        return [found for item in value for found in _files_in(item)]
    if isinstance(value, dict):
        return [found for item in value.values() for found in _files_in(item)]
    found = file_at(value)
    return [found] if found is not None else []


def is_cloud(at: str) -> bool:
    return isinstance(file_at(at), Cloud)


def is_file(value: object) -> bool:
    """Whether a parameter or a samplesheet's cell names a file Comeni can place."""
    return isinstance(file_at(value), Local | Cloud)


def where(value: str) -> str:
    """The place a file is read from: its path, or its URI (`file:///a` is `/a`)."""
    found = file_at(value)
    return found.path if isinstance(found, Local) else found.uri if isinstance(found, Cloud) \
        else value


class Placed(BaseModel):
    """One file and its place."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    file: DataFile
    param: str
    """The parameter it answers."""
    sample: str | None = None
    """The key of its sample; `None` for a file of the whole study."""
    to: str
    """Its place, under the run's inputs. No other file has it, even where case is ignored."""
    renamed: bool = False
    """It must be found under this name: a saved direct pipeline pairs files by their names."""


class _Rows(BaseModel):
    rows: list[dict[str, Any]]


class _Folder(BaseModel):
    """A parameter that reads every file of its folder by a pattern."""

    pattern: str


class Placement(BaseModel):
    """Every file of these parameters with its place."""

    model_config = ConfigDict(frozen=True)

    files: list[Placed]
    params: dict[str, Any]
    """Each parameter, with a planned file's place (`Placed.to`) where the file was named."""

    def answered(self, where: Mapping[str, str]) -> dict[str, Any]:
        """The parameters as they are read, each file at the address `where` gives its place."""
        def cell(value: Any) -> Any:
            return where[value] if isinstance(value, _Place) else value

        found: dict[str, Any] = {}
        for name, value in self.params.items():
            if isinstance(value, _Rows):
                found[name] = [{column: cell(v) for column, v in row.items()}
                               for row in value.rows]
            elif isinstance(value, _Folder):
                one = next(p for p in self.files if p.param == name)
                found[name] = f"{str(where[one.to]).rpartition('/')[0]}/{value.pattern}"
            else:
                found[name] = cell(value)
        return found


class _Place(str):
    """A place, told apart from a value that happens to read like one."""

    __slots__ = ()


class _Planner:
    def __init__(self, known: Iterable[DataFile]) -> None:
        self._known = {f.at: f for f in known}
        self._at: dict[str, Placed] = {}
        self._study: dict[str, str] = {}
        self.files: list[Placed] = []

    def file(self, at: str) -> DataFile:
        where = PurePosixPath(at)
        return self._known.get(at) or DataFile(at=at, name=where.name, folder=str(where.parent))

    def place(self, param: str, at: str, sample: str | None = None,
              named: str | None = None) -> _Place:
        if sample is None and at in self._study:
            return _Place(self._study[at])  # one file of the study is delivered once
        file = self.file(at)
        folder = f"{param}/{sample}" if sample is not None and named is None else param
        tries = ([named] if named is not None
                 else [file.name,
                       *(f"{n}_{file.name}" for n in range(2, len(self.files) + 3))])
        for name in tries:
            to = f"{folder}/{name}"
            held = self._at.get(to.lower())
            if held is not None and (held.file.at, held.to) == (at, to):
                return _Place(to)
            if held is None:
                made = Placed(file=file, param=param, sample=sample, to=to,
                              renamed=named is not None)
                self._at[to.lower()] = made
                self.files.append(made)
                if sample is None:
                    self._study[at] = to
                return _Place(to)
        raise PlaceClash(f"two files would both be {folder}/{named}")


def _suffix(name: str) -> str:
    return name[name.index("."):] if "." in name else ""


def plan(params: Mapping[str, Any], known: Iterable[DataFile] = ()) -> Placement:
    """Where each file `params` names goes. `known` are the files of the dataset, which say what
    each was found as.

    A samplesheet (a list of rows) gives each sample a folder of its own. `{"stage": […]}`, which a
    saved direct pipeline takes, gives each sample's files its key, read 1 and 2 as `_R1` and `_R2`,
    in one folder a pattern reads. Anything else that names a file is one file of the study."""
    planner = _Planner(known)
    made: dict[str, Any] = {}
    for param, value in params.items():
        if isinstance(value, dict) and isinstance(value.get("stage"), list):
            made[param] = _staged(planner, param, value["stage"])
        elif isinstance(value, dict) and isinstance(value.get("pattern"), str):
            made[param] = value["pattern"]
        elif isinstance(value, list) and value and all(isinstance(row, dict) for row in value):
            made[param] = _table(planner, param, value)
        else:
            made[param] = planner.place(param, where(value)) if is_file(value) else value
    return Placement(files=planner.files, params=made)


def _table(planner: _Planner, param: str, rows: list[dict]) -> _Rows:
    names = list(dict.fromkeys(str(row.get(SAMPLE, "")) for row in rows))
    # A samplesheet written by hand may hold any name; the workflow refuses it, and until then it
    # is no folder's name either.
    folders = dict(zip(names, keys(names), strict=True))
    return _Rows(rows=[
        {column: planner.place(param, where(cell), folders[str(row.get(SAMPLE, ""))])
         if is_file(cell) else cell for column, cell in row.items()} for row in rows])


def _staged(planner: _Planner, param: str, samples: list[dict]) -> _Folder:
    for sample in samples:
        [stem] = keys([str(sample[SAMPLE])])
        files = [where(at) for at in sample["files"]]
        for n, at in enumerate(files, 1):
            mate = f"_R{n}" if len(files) == 2 else ""
            planner.place(param, at, stem, f"{stem}{mate}{_suffix(planner.file(at).name)}")
    paired = any(len(s["files"]) == 2 for s in samples)
    return _Folder(pattern="*_R{1,2}.*" if paired else "*")


class Destination(ABC):
    """Somewhere files are read from: this machine, a cluster, a bucket, an archive."""

    @abstractmethod
    def deliver(self, placed: Placed) -> str:
        """Make this file readable there, and say at what address. Raises when it could not be, or
        when what arrived is not what was sent."""

    def finished(self) -> None:
        """Every file has been delivered."""
        return None


def deliver(placement: Placement, to: Destination) -> dict[str, str]:
    """Each place's address at a destination."""
    where = {placed.to: to.deliver(placed) for placed in placement.files}
    to.finished()
    return where
