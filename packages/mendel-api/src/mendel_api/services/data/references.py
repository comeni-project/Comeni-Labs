"""Reference selection from the saved inventory, using opaque IDs at the agent boundary."""

from pathlib import PurePosixPath

from comeni_core.data.dataset import Reference
from comeni_core.data.fact import Fact
from comeni_core.diagnostics import coded
from comeni_core.egress.agent import ReferenceCandidate

from mendel_api.db import session_scope
from mendel_api.models import AnalysisData
from mendel_api.services import decisions, inspect, registry
from mendel_api.services.data import files, grouping, kinds, stored
from mendel_api.services.data.scan import REFERENCE_FOLDERS
from mendel_api.settings import settings


def measured_facts(file: files.FileReader) -> list[Fact]:
    """A reference's facts, from its head, as a sample's are: a local file or a cloud object
    read through Wiener (#653)."""
    found = inspect.inspect_sample([(file.name, file.head(inspect.HEAD_BYTES))],
                                   registry.stack(), None, sizes=(file.size(),))
    return grouping.facts(found)


def candidates(row: AnalysisData) -> list[ReferenceCandidate]:
    study = sorted(t for t, grain in registry.stack().vocabulary.grains.items()
                   if str(grain) == "study")
    readers = kinds.readers()
    selected = {r.file.at: r.type_id for r in stored.references(row.references)}
    result = []
    for found in stored.files(row):
        if found.sample or found.recognised == "fastq.reads":
            continue
        path = PurePosixPath(found.file.folder) / found.file.name
        name = path.name.lower().removesuffix(".gz")
        types = []
        for type_id in study:
            suffix = "." + type_id.rsplit(".", 1)[-1]
            family = next((r.extensions for r in readers if suffix in r.extensions), [suffix])
            if any(name.endswith(extension) for extension in family):
                types.append(type_id)
        exact = [t for t in types if name.endswith("." + t.rsplit(".", 1)[-1])]
        if exact:
            types = exact
        if found.file.at in selected:
            types = sorted(set([*types, selected[found.file.at]]))
        if not types:
            continue
        collection = (path.parent.parent.name if path.parent.name.lower() in REFERENCE_FOLDERS
                      else path.parent.name)
        result.append(ReferenceCandidate(
            id=found.file.identity, name=path.name[:256],
            collection=(collection or "data")[:256], types=types,
            selected=found.file.at in selected))
    return result


def choose(draft_id: str, selected_id: str, type_id: str, because: str) -> str:
    with session_scope() as db:
        row = db.get(AnalysisData, draft_id, with_for_update=True)
        if row is None:
            raise ValueError(coded(
                "MI0226", "read the analysis's data before choosing a reference"))
        available = candidates(row)
        candidate = next((c for c in available if c.id == selected_id), None)
        if candidate is None or type_id not in candidate.types:
            raise ValueError(coded(
                "MI0226", "choose a file and reference kind offered by read_data"))
        if (row.scan or {}).get("state") == "scanning":
            raise ValueError(coded("MI0226", "wait for the current file read to finish"))
        listed = stored.files(row)
        file = next(f.file for f in listed if f.file.identity == selected_id)
        before = stored.references(row.references)
        if any(r.file.at == file.at and r.type_id == type_id for r in before):
            return candidate.name
        # Read just the chosen reference, never rescan the sample files: a local file inside
        # the data roots, or a cloud object through Wiener (#653).
        try:
            chosen = files.reader(file, settings.data_roots)
            made = Reference(file=chosen.record(), type_id=type_id, origin="ai", reason=because,
                             facts=measured_facts(chosen))
        except (ValueError, OSError):
            raise ValueError(coded("MI0221", "the selected reference is no longer accessible; "
                                   "refresh Data")) from None
        kept = [r for r in before if r.type_id != type_id and r.file.at != file.at]
        stored.put_references(row, [*kept, made])
        now = {r.file.at for r in [*kept, made]}
        was = {r.file.at for r in before}
        stored.put_files(row, [
            f.model_copy(update={"used_as": "reference"}) if f.file.at in now
            else f.model_copy(update={"used_as": "candidate"}) if f.file.at in was else f
            for f in listed])
        row.revision = (row.revision or 0) + 1
        db.flush()
    decisions.data_changed(draft_id)
    return candidate.name
