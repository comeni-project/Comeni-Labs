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

import os
from abc import ABC, abstractmethod
from typing import Any

from comeni_core.artifact.pipeline import InputForm, Pipeline
from pydantic import BaseModel

SAMPLE = "sample"
"""The samplesheet's first column, the sample's name (`build/Samplesheet.tsx`, Wiener's CSV)."""


class Missing(BaseModel):
    channel: str
    type_id: str
    why: str


class Bindings(BaseModel):
    params: dict[str, Any] = {}
    missing: list[Missing] = []
    summary: str = ""


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


class SampleBinding(ABC):
    """How the kept samples answer a pipeline's per-sample channels, for one input form (#649):
    chosen from `BINDINGS`, as the compiler chooses `inputs.FORMS`, so `bind` never compares
    the form."""

    @abstractmethod
    def bind_channel(self, pipeline: Pipeline, channel, mine: list[dict],
                     params: dict[str, Any], rows: dict[str, dict[str, str]],
                     missing: list[Missing]) -> None:
        """Answer one per-sample channel with its samples, `mine`."""

    def finish(self, pipeline: Pipeline, kept: list[dict], rows: dict[str, dict[str, str]],
               columns: dict[str, dict[str, str]], missing: list[Missing],
               params: dict[str, Any]) -> None:
        """Anything the whole form needs once every channel is answered."""
        return None


def _lone(channel, mine: list[dict], missing: list[Missing]) -> bool:
    """A pair channel given a sample with one file: refused with its names, never dropped (a
    pattern) or failed inside Nextflow (a sheet's required second column)."""
    lone = [s["name"] for s in mine if len(s["files"]) != 2]
    if len(channel.columns) != 2 or not lone:
        return False
    missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                           why=f"this pipeline reads pairs; {', '.join(lone[:3])} has one file"))
    return True


class StagedBinding(SampleBinding):
    """A direct pipeline: each channel's samples sent as `stage`, which Wiener links into the
    run's own folder under their names."""

    def bind_channel(self, pipeline, channel, mine, params, rows, missing) -> None:
        # `fromFilePairs` reads pairs only: a lone file would be dropped without a word.
        if not _lone(channel, mine, missing):
            params[channel.param] = {"stage": [{"sample": s["name"], "files": s["files"]}
                                               for s in mine]}


class RowBinding(SampleBinding):
    """A samplesheet pipeline: each sample is a row, its files in the channel's columns, and
    the sheet's facts filled from measurements or the person's columns."""

    def bind_channel(self, pipeline, channel, mine, params, rows, missing) -> None:
        # The second column may be blank only where a sheet fact reads the row (#466).
        blank = len(channel.columns) == 2 and any(
            f.from_row and f.column == channel.columns[1] for f in pipeline.sheet_facts)
        if not blank and _lone(channel, mine, missing):
            return
        for s in mine:
            row = rows.setdefault(s["name"], {SAMPLE: s["name"]})
            row.update(dict(zip(channel.columns, s["files"], strict=False)))

    def finish(self, pipeline, kept, rows, columns, missing, params) -> None:
        if not rows:
            return
        by_name = {s["name"]: s for s in kept}
        # **Every row has every column**, blank where empty: Wiener writes the CSV's header from
        # the rows, and a short first row would drop a column for every sample (Checkpoint B).
        header = [SAMPLE, *[c for ch in pipeline.channels if ch.grain.value == "sample"
                            and ch.table is None for c in ch.columns]]
        for fact in pipeline.sheet_facts:
            if fact.from_row is not None:
                continue  # the row states it: its file cell is there or blank (Checkpoint B)
            header.append(fact.column)
            given = columns.get(fact.measurement, {})
            for name, row in rows.items():
                values = {f["measurement"]: f.get("value") for f in by_name[name]["facts"]}
                value = values.get(fact.measurement)
                if value is None and given.get(name, "").strip():
                    value = given[name].strip()
                if value is not None:
                    row[fact.column] = str(value).lower() if isinstance(value, bool) else str(value)
                elif fact.required:
                    missing.append(Missing(channel=fact.column, type_id=fact.describes,
                                           why=f"{name} has no {fact.measurement}: measure it or "
                                               f"give it in a column named {fact.measurement}"))
        params["input"] = [{column: row.get(column, "") for column in dict.fromkeys(header)}
                           for row in rows.values()]


BINDINGS: dict[InputForm, SampleBinding] = {
    InputForm.DIRECT: StagedBinding(),
    InputForm.SAMPLESHEET: RowBinding(),
}


def _gone(paths: list[str]) -> list[str]:
    """Local files that are not there now. A cloud file is not looked for here: Mendel's API
    holds no keys, and Wiener refuses a run whose object it cannot read (#516)."""
    return [os.path.basename(p) for p in paths
            if not p.startswith(("s3://", "az://")) and not os.path.exists(p)]


def bind(pipeline: Pipeline | None, samples: list[dict], references: list[dict],
         columns: dict[str, dict[str, str]] | None = None) -> Bindings:
    """`columns` are the person's (`{name: {sample: value}}`): a fact the pipeline's samplesheet
    asks for and nothing measured is taken from the column of that measurement's name."""
    columns = columns or {}
    if pipeline is None:
        return Bindings(missing=[Missing(channel="", type_id="",
                                         why="keep the pipeline first: a run is of a kept one")])
    kept = [s for s in samples if not s.get("left_out")]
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
            mine = [s for s in kept if s.get("type_id") == channel.type_id]
            if not mine:
                if channel.optional:
                    params[channel.param] = ""
                else:
                    missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                           why=f"no kept sample is {channel.type_id}"))
                continue
            gone = [f for s in mine for f in _gone(s["files"])]
            if gone:
                missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                       why=f"file not found: {', '.join(gone[:3])}"))
                continue
            used_samples.update(s["name"] for s in mine)
            form.bind_channel(pipeline, channel, mine, params, rows, missing)
            continue
        of_kind = [r for r in references if r["type_id"] == channel.type_id]
        if len(of_kind) > 1:
            missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                   why=f"two references are {channel.type_id} "
                                       f"({', '.join(r['name'] for r in of_kind)}): remove one"))
            continue
        ref = of_kind[0] if of_kind else None
        if ref is not None:
            if _gone([ref["path"]]):
                missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                       why=f"file not found: {ref['name']}"))
                continue
            params[channel.param] = ref["path"]
            used_refs.add(ref["path"])
            continue
        single = [s for s in kept if s.get("type_id") == channel.type_id and len(s["files"]) == 1]
        if len(single) == 1 and not _gone(single[0]["files"]):
            params[channel.param] = single[0]["files"][0]
        elif channel.optional:
            params[channel.param] = ""
        else:
            missing.append(Missing(channel=channel.name, type_id=channel.type_id,
                                   why=f"no reference is {channel.type_id}"))
    form.finish(pipeline, kept, rows, columns, missing, params)
    sample_count = len(used_samples)
    words = [_plural(sample_count, "sample")]
    if used_refs:
        words.append(_plural(len(used_refs), "reference"))
    return Bindings(params=params if not missing else {}, missing=missing,
                    summary=", ".join(words))


def for_draft(draft_id: str) -> tuple[Pipeline | None, Bindings]:
    """The kept pipeline of this analysis, if there is one, and its inputs from the data now."""
    from comeni_core import yaml_strict

    from mendel_api.db import session_scope
    from mendel_api.models import AnalysisData
    from mendel_api.services import drafts as draft_service

    with session_scope() as db:
        row = db.get(AnalysisData, draft_id)
        samples = list(row.samples or []) if row else []
        references = list(row.references or []) if row else []
        columns = dict(row.columns or {}) if row else {}
    path = draft_service.artifact_path(draft_id)
    pipeline = (Pipeline.model_validate(yaml_strict.load(path))
                if path is not None and path.is_file() else None)
    return pipeline, bind(pipeline, samples, references, columns)
