"""A run's inputs, answered from the analysis's data (#508, #511): **no path is typed**.

Each channel the kept `pipeline.yml` declares is answered by type:

- a **per-sample** channel by the kept samples of its type. In a samplesheet pipeline they are
  the sheet's rows, in the artifact's column order. In a direct one they are sent as `stage`: the
  samples and their files, which Wiener links into the run's own folder and points the parameter
  at, so exactly these files are read, not whatever else shares their folder;
- a **study** channel by the reference of its type, or by the one sample file of that type;
- an optional channel nothing answers is sent empty, which runs without it.

Anything else is `missing`, with why, and the run is not sent. Built when the run is sent; never
written to the draft or to a table (invariant 15).
"""

from abc import ABC, abstractmethod
from typing import Any

from comeni_core.artifact.pipeline import InputForm, Pipeline
from comeni_core.data.dataset import DataFile, Dataset, Sample
from comeni_core.data.params import Staged, StagedSample
from pydantic import BaseModel

from mendel_api.services.data.files import trouble

SAMPLE = "sample"
"""The samplesheet's first column, the sample's key (`build/Samplesheet.tsx`, Wiener's CSV)."""


class Missing(BaseModel):
    channel: str
    type_id: str
    why: str


class Bindings(BaseModel):
    params: dict[str, Any] = {}
    data: Dataset | None = None
    """The dataset `params` is answered from, sent with it: the run keeps it, and refuses to start
    on a file that is not the one it describes."""
    missing: list[Missing] = []
    summary: str = ""


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


class SampleBinding(ABC):
    """How the kept samples answer a pipeline's per-sample channels, for one input form (#649):
    chosen from `BINDINGS`, as the compiler chooses `inputs.FORMS`, so `bind` never compares
    the form."""

    @abstractmethod
    def bind_channel(self, pipeline: Pipeline, channel, mine: list[Sample],
                     params: dict[str, Any], rows: dict[str, dict[str, str]],
                     missing: list[Missing]) -> None:
        """Answer one per-sample channel with its samples, `mine`."""

    def finish(self, pipeline: Pipeline, data: Dataset, rows: dict[str, dict[str, str]],
               missing: list[Missing],
               params: dict[str, Any]) -> None:
        """Anything the whole form needs once every channel is answered."""
        return None


def _lone(channel, mine: list[Sample], missing: list[Missing]) -> bool:
    """A pair channel given a sample with one file: refused with its names, never dropped (a
    pattern) or failed inside Nextflow (a sheet's required second column)."""
    lone = [s.name for s in mine if len(s.files) != 2]
    if len(channel.columns) != 2 or not lone:
        return False
    missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                           why=f"this pipeline reads pairs; {', '.join(lone[:3])} has one file"))
    return True


class StagedBinding(SampleBinding):
    """A direct pipeline: each channel's samples sent as `stage`, which Wiener links into the
    run's own folder under their keys."""

    def bind_channel(self, pipeline, channel, mine, params, rows, missing) -> None:
        # `fromFilePairs` reads pairs only: a lone file would be dropped without a word.
        if not _lone(channel, mine, missing):
            params[channel.param] = Staged(stage=[
                StagedSample(sample=s.key, files=s.paths) for s in mine]).model_dump()


class RowBinding(SampleBinding):
    """A samplesheet pipeline: each sample is a row under its key, its files in the channel's
    columns, and the sheet's facts filled from measurements or the person's columns."""

    def bind_channel(self, pipeline, channel, mine, params, rows, missing) -> None:
        # The second column may be blank only where a sheet fact reads the row (#466).
        blank = len(channel.columns) == 2 and any(
            f.from_row and f.column == channel.columns[1] for f in pipeline.sheet_facts)
        if not blank and _lone(channel, mine, missing):
            return
        for s in mine:
            row = rows.setdefault(s.key, {SAMPLE: s.key})
            row.update(dict(zip(channel.columns, s.paths, strict=False)))

    def finish(self, pipeline, data, rows, missing, params) -> None:
        if not rows:
            return
        by_key = {s.key: s for s in data.kept}
        # **Every row has every column**, blank where empty: Wiener writes the CSV's header from
        # the rows, and a short first row would drop a column for every sample (Checkpoint B).
        header = [SAMPLE, *[c for ch in pipeline.channels if ch.grain.value == "sample"
                            and ch.table is None for c in ch.columns]]
        for fact in pipeline.sheet_facts:
            if fact.from_row is not None:
                continue  # the row states it: its file cell is there or blank (Checkpoint B)
            header.append(fact.column)
            for key, row in rows.items():
                sample = by_key[key]
                value = sample.value(fact.measurement)
                if value is None:
                    value = data.label(fact.measurement, sample) or None
                if value is not None:
                    row[fact.column] = str(value).lower() if isinstance(value, bool) else str(value)
                elif fact.required:
                    missing.append(Missing(channel=fact.column, type_id=fact.describes,
                                           why=f"{sample.name} has no {fact.measurement}: measure "
                                               f"it or give it in a column named "
                                               f"{fact.measurement}"))
        params["input"] = [{column: row.get(column, "") for column in dict.fromkeys(header)}
                           for row in rows.values()]


BINDINGS: dict[InputForm, SampleBinding] = {
    InputForm.DIRECT: StagedBinding(),
    InputForm.SAMPLESHEET: RowBinding(),
}


def _trouble(files: list[DataFile]) -> str | None:
    """Why these files may not be sent: one is gone, or is not what was measured (audit 2, D3)."""
    found = [said for f in files if (said := trouble(f)) is not None]
    return "; ".join(found[:3]) or None


def bind(pipeline: Pipeline | None, data: Dataset) -> Bindings:
    """A fact the pipeline's samplesheet asks for and nothing measured is taken from the person's
    column of that measurement's name."""
    if pipeline is None:
        return Bindings(missing=[Missing(channel="", type_id="",
                                         why="keep the pipeline first: a run is of a kept one")])
    kept = data.kept
    params: dict[str, Any] = {}
    missing: list[Missing] = []
    rows: dict[str, dict[str, str]] = {}
    used_refs: set[str] = set()
    used_samples: set[str] = set()
    form = BINDINGS[pipeline.input_form]
    for channel in pipeline.channels:
        if channel.table is not None:
            missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                   why="a table of several items is not answered from Data yet"))
            continue
        if channel.grain.value == "sample":
            mine = [s for s in kept if s.type_id == channel.type_id]
            if not mine:
                if channel.optional:
                    params[channel.param] = ""
                else:
                    missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                           why=f"no kept sample is {channel.type_id}"))
                continue
            if why := _trouble([f for s in mine for f in s.files]):
                missing.append(Missing(channel=channel.name, type_id=channel.type_id, why=why))
                continue
            used_samples.update(s.key for s in mine)
            form.bind_channel(pipeline, channel, mine, params, rows, missing)
            continue
        of_kind = [r for r in data.references if r.type_id == channel.type_id]
        if len(of_kind) > 1:
            missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                   why=f"two references are {channel.type_id} "
                                       f"({', '.join(r.file.name for r in of_kind)}): remove one"))
            continue
        ref = of_kind[0] if of_kind else None
        if ref is not None:
            if why := _trouble([ref.file]):
                missing.append(Missing(channel=channel.name, type_id=channel.type_id, why=why))
                continue
            params[channel.param] = ref.file.at
            used_refs.add(ref.file.at)
            continue
        single = [s for s in kept if s.type_id == channel.type_id and len(s.files) == 1]
        if len(single) == 1:
            if why := _trouble(single[0].files):
                missing.append(Missing(channel=channel.name, type_id=channel.type_id, why=why))
            else:
                params[channel.param] = single[0].files[0].at
        elif channel.optional:
            params[channel.param] = ""
        else:
            missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                   why=f"no reference is {channel.type_id}"))
    form.finish(pipeline, data, rows, missing, params)
    sample_count = len(used_samples)
    words = [_plural(sample_count, "sample")]
    if used_refs:
        words.append(_plural(len(used_refs), "reference"))
    # What the run is given and no more: a sample left out, or of a kind this pipeline does not
    # read, is not part of it.
    sent = data.model_copy(update={
        "samples": [s for s in kept if s.key in used_samples
                    or any(params.get(c.param) == s.files[0].at for c in pipeline.channels)],
        "references": [r for r in data.references if r.file.at in used_refs]})
    return Bindings(params=params if not missing else {}, missing=missing,
                    data=sent if not missing else None,
                    summary=", ".join(words))


def for_draft(draft_id: str) -> tuple[Pipeline | None, Bindings]:
    """The kept pipeline of this analysis, if there is one, and its inputs from the data now."""
    from comeni_core import yaml_strict

    from mendel_api.db import session_scope
    from mendel_api.models import AnalysisData
    from mendel_api.services import drafts as draft_service
    from mendel_api.services.data import stored

    with session_scope() as db:
        row = db.get(AnalysisData, draft_id)
        data = stored.dataset(row)
        read = stored.scan(row).read if row is not None else None
        unread = read is not None and sorted(read) != sorted(row.folders or [])
    path = draft_service.artifact_path(draft_id)
    pipeline = (Pipeline.model_validate(yaml_strict.load(path))
                if path is not None and path.is_file() else None)
    if unread and pipeline is not None:
        # The samples are still the last ones read well, from other folders.
        return pipeline, Bindings(missing=[Missing(
            channel="", type_id="", why="the folders chosen on Data have not been read: "
                                        "press Read again there")])
    return pipeline, bind(pipeline, data)
