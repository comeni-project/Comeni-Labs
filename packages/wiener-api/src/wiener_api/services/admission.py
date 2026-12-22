"""What a run may be given: one set of checks, for submitting, previewing and launching it.

Each entry point used to check its own subset in its own way, so the run sheet could say a run
would go and the submit then refuse it, or a launch find what the submit had passed. Here each
check is one class, `CHECKS` lists them, and `admit` runs them all. A check whose input the
caller does not have (no runner yet, no artifact in a preview) passes, so no caller picks checks.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, NamedTuple

from comeni_core.data.dataset import DataFile
from comeni_core.data.placement import PlaceClash, Unplaceable, params_files, plan
from comeni_core.diagnostics import coded

from wiener_api.services import artifacts, launcher
from wiener_api.services.manifest import changed


@dataclass(frozen=True)
class AdmissionRequest:
    params: Mapping[str, object]
    artifact_id: str | None = None
    """The pipeline the run fills; `None` in a preview, which knows only the values."""
    runner: object | None = None
    """The place it runs (`runners.base.Runner`)."""
    sources: object | None = None
    """The cloud sources it may read (`sources.Sources`)."""
    roots: Sequence[Path] | None = None
    """The folders it may read from; `None` where none are configured."""
    described: Sequence[DataFile] | None = None
    """The files the analysis's data describes, when it sent them."""
    recorded: Sequence[DataFile] | None = None
    """The files as they were when the run was sent, at launch (the run's manifest)."""


class Refusal(NamedTuple):
    detail: str | dict
    """A coded sentence (`coded()`), or the structured body a person's form reads, whose
    `message` is the coded sentence."""

    def says(self) -> str:
        return self.detail if isinstance(self.detail, str) else self.detail["message"]

    @property
    def code(self) -> str:
        return self.says().split(":", 1)[0]


class Check(ABC):
    name: ClassVar[str]

    @abstractmethod
    def refusal(self, request: AdmissionRequest) -> Refusal | None: ...


class HolesFilled(Check):
    """A run fills exactly the values its pipeline leaves open."""

    name = "holes filled"

    def refusal(self, request):
        if request.artifact_id is None:
            return None
        holes = artifacts.declared_holes(request.artifact_id)
        supplied = set(request.params)
        if supplied == holes:
            return None
        return Refusal({
            "message": coded("MW0102", "a run fills exactly the parameters the artifact leaves "
                                       "null"),
            "declared": sorted(holes), "unknown": sorted(supplied - holes),
            "missing": sorted(holes - supplied)})


class NoEmptyValues(Check):
    """`""` means "run without it" only for an input the pipeline takes as optional (#460)."""

    name = "no empty values"

    def refusal(self, request):
        if request.artifact_id is None:
            return None
        optional = artifacts.optional_holes(request.artifact_id)
        empty = sorted(name for name, value in request.params.items()
                       if isinstance(value, str) and not value.strip() and name not in optional)
        if not empty:
            return None
        return Refusal({"message": coded("MW0102", "a required parameter cannot be left empty"),
                                  "declared": sorted(artifacts.declared_holes(request.artifact_id)),
                                  "empty": empty})


class FilesPlaceable(Check):
    """Every file named is somewhere a run can be given it from (`placement.file_at`)."""

    name = "files placeable"

    def refusal(self, request):
        nowhere = launcher.unplaceable(dict(request.params))
        return None if nowhere is None else Refusal(
            coded("MW0113", f"{nowhere.text}: {nowhere.why}"))


class InsideRoots(Check):
    """A run reads only from the data folders and configured sources (#508, #516)."""

    name = "inside the roots"

    def refusal(self, request):
        params = dict(request.params)
        cloud = launcher.cloud_uris(params)
        if request.roots is None and not cloud:
            return None
        known = request.sources

        def owned(uri):
            return known is not None and known.owner(uri) is not None

        # A value that names no place at all is `FilesPlaceable`'s to refuse, once.
        nowhere = {f.text for f in params_files(params) if isinstance(f, Unplaceable)}
        outside = [p for p in launcher.paths_outside(params, list(request.roots or []), owned=owned)
                   if p not in nowhere]
        return Refusal(coded("MW0103", f"{outside[0]} is outside the folders runs read from")) \
            if outside else None


class FilesDescribed(Check):
    """Every file named has a place of its own and is one the analysis's data describes."""

    name = "files described"

    def refusal(self, request):
        try:
            named = {placed.file.at for placed in plan(dict(request.params)).files}
        except PlaceClash as two:
            return Refusal(coded("MW0113", str(two)))
        if request.described is not None and named - {f.at for f in request.described}:
            return Refusal(coded("MW0113", "this run names a file its data does not describe; "
                                           "send it again from the analysis"))
        return None


class PatternsFit(Check):
    """Staged cloud samples are read in place by one pattern over their folder (#516)."""

    name = "patterns fit"

    def refusal(self, request):
        params = dict(request.params)
        if request.sources is None or not launcher.staged_cloud(params):
            return None
        _, why = launcher.cloud_patterns(params, request.sources)
        return Refusal(coded("MW0108", f"these cloud samples cannot be read in place: {why}")) \
            if why else None


class CloudReadable(Check):
    """The place can read the cloud data the run names, and the data can be read now."""

    name = "cloud readable"

    def refusal(self, request):
        params = dict(request.params)
        if request.sources is None or not launcher.cloud_uris(params):
            return None
        if request.runner is not None:
            cannot = request.runner.cannot_read(launcher.pattern_sources(params, request.sources))
            if cannot:
                return Refusal(coded("MW0106", cannot[0]))
        why = launcher.unreadable(params, request.sources)
        return Refusal(coded("MW0106", why)) if why else None


class FilesUnchanged(Check):
    """The files are as they were when the run was sent (audit 2, D6)."""

    name = "files unchanged"

    def refusal(self, request):
        if request.recorded is None:
            return None
        why = changed(request.recorded, request.sources)
        return Refusal(coded("MW0110", why)) if why else None


CHECKS: tuple[Check, ...] = (HolesFilled(), FilesPlaceable(), InsideRoots(), FilesDescribed(),
                             PatternsFit(), CloudReadable(), NoEmptyValues(), FilesUnchanged())


def admit(request: AdmissionRequest) -> list[Refusal]:
    """Every check's refusal, in order; empty when the run may go."""
    return [r for check in CHECKS if (r := check.refusal(request)) is not None]
