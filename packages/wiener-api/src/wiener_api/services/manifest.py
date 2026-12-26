"""What a run read: its dataset, and where each file went (audit 2, D7).

Written when the run is sent and completed when its files are delivered. It lives in the run's own
folder with its other data, never in a table (invariant 15), and goes when the run is deleted. The
Run page, its outputs and its report read the run's samples from here, not from what the analysis
holds today.
"""

from collections.abc import Iterable
from pathlib import Path

from comeni_core.data.dataset import DataFile, Dataset, stamp
from comeni_core.data.placement import Placement, is_cloud
from pydantic import BaseModel, ConfigDict

from wiener_api.runners.store import StoreError

FILE = "manifest.json"


class Delivered(BaseModel):
    """One file the run was given."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    at: str
    name: str
    param: str
    sample: str | None = None
    """The key of its sample."""
    read_at: str
    """Where the tasks read it. A cloud file is named by its own address, never by the signed link
    it was read through."""


class Manifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    data: Dataset | None = None
    """`None` for a run sent by hand, which names its files in its parameters alone."""
    delivered: list[Delivered] = []

    def write(self, workdir: Path) -> None:
        workdir.mkdir(parents=True, exist_ok=True)
        (workdir / FILE).write_text(self.model_dump_json(indent=2))

    @classmethod
    def of(cls, workdir: Path) -> "Manifest | None":
        """`None` for a run from before 0.0.5, which kept none."""
        try:
            return cls.model_validate_json((workdir / FILE).read_text())
        except (OSError, ValueError):
            return None

    def with_places(self, placement: Placement, where: dict[str, str]) -> "Manifest":
        return self.model_copy(update={"delivered": [
            Delivered(at=p.file.at, name=p.file.name, param=p.param, sample=p.sample,
                      read_at=p.file.at if is_cloud(p.file.at) else where[p.to])
            for p in placement.files]})


def changed(files: Iterable[DataFile], known) -> str:
    """Why these files are not the ones that were measured, or `""` (audit 2, D3). A file read
    before stamps were kept is only looked for."""
    listed: dict[str, dict[str, str]] = {}
    for file in files:
        if is_cloud(file.at):
            folder = file.at.rsplit("/", 1)[0] + "/"
            source = known.owner(file.at)
            if source is None:
                return f"{file.name} is in no cloud data source"
            if folder not in listed:
                try:
                    found = source.store.list(source.key_of(folder))
                except StoreError as failed:
                    return f"{source.label} could not be read: {failed}"
                listed[folder] = {f.name: stamp(f.size, f.version) for f in found.files}
            now = listed[folder].get(file.at.rsplit("/", 1)[1])
        else:
            try:
                st = Path(file.at).stat()
                now = stamp(st.st_size, st.st_mtime_ns)
            except OSError:
                now = None
        if now is None:
            return f"{file.name} is gone"
        if file.stamp and file.stamp != now:
            return f"{file.name} changed after it was read; read the data again on Data"
    return ""
