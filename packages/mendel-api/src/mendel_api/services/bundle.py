"""A kept pipeline, as a zip somebody else can run.

**Mendel's half of the courier — A179.** `docs/design/wiener.md` §12: the browser fetches the
artifact from here and posts it to Wiener, so `mendel-api` never learns Wiener exists and
`execution-boundary.md` §9's rejection of a Mendel→Wiener API stays intact rather than quietly
bending. Nothing in this module knows a Wiener URL, a Wiener id, or that a run is what happens
next.

**The Nextflow is re-emitted rather than copied**, which is the one decision here worth stating.
A gate writes `main.nf` and `nextflow.config` into the draft directory as a side effect of
running, so copying them would make the bundle's contents depend on whether somebody had gated —
and an un-gated draft would ship a directory with no workflow in it. Emitting from `pipeline.yml`
is exactly what `mendel emit` does: no registry, no network, byte-identical for the same
artifact. **The artifact is the pipeline**, and everything else in the zip is derived from it.

**An allowlist, not a sweep.** The draft directory accumulates `work/`, `.nextflow.log` and
whatever a stub gate materialised, none of which is the pipeline. The archive holds the four
entries §12's diagram names, plus what makes a download usable on its own (#619): a README,
the pipeline report, and the `test` profile's samplesheet when there is one. That is the same reason
`declared_entries()` replaced a `rglob("*")` when the registry became a submodule: a directory
grows things nobody chose. Each added entry is derived from `pipeline.yml`, like the rest.
"""

import io
import zipfile
from collections.abc import Iterable
from datetime import date
from importlib import metadata
from pathlib import Path
from typing import Literal

from comeni_core.artifact.pipeline import Pipeline
from comeni_report.build import build_report
from comeni_report.facts import ReportInputs
from mendel_compiler import pipeline_file, readme
from mendel_compiler.emit import emit, emit_config, test_profile_missing
from mendel_compiler.inputs import form_of

from mendel_api.settings import settings

MODULES = "modules"
"""Where `keep` puts the vendored source, and where every `include` in the emitted workflow
points. Named once so the archive and `services/drafts.py` cannot disagree about it."""


WORKFLOW = "main.nf"
"""The workflow's name in the archive."""


def _directory(draft_id: str) -> Path:
    """The source seam. Server-chosen, never client-supplied — invariant 15, and the same
    derivation `drafts._output_root` and `gates._directory` already make."""
    return settings.draft_root / draft_id


def of(draft_id: str) -> bytes:
    """The zip. Raises `KeyError` when nothing has been kept under this id.

    **Deterministic, and that is load-bearing rather than tidy.** Wiener content-addresses what
    it is handed over the sorted (path, sha256) pairs, so two people submitting the same
    pipeline must produce the same digest. A zip carries timestamps; these entries are written
    with a fixed one, in sorted order, so the archive says nothing the tree does not.
    """
    return archive(*kept(draft_id))


def kept(draft_id: str) -> tuple[str, Pipeline, list[tuple[str, Path]]]:
    """What `keep` wrote under this id: the file's text, its pipeline, and the module files by
    their names in an archive. Raises `KeyError` when nothing has been kept."""
    directory = _directory(draft_id)
    artifact = directory / pipeline_file.FILENAME
    if not artifact.is_file():
        raise KeyError(draft_id)
    modules = directory / MODULES
    return artifact.read_text(), pipeline_file.load(artifact), [
        (f"{MODULES}/{path.relative_to(modules)}", path)
        for path in sorted(p for p in modules.rglob("*") if p.is_file())
    ]


def runnable(artifact: str, pipeline: Pipeline, modules: Iterable[tuple[str, Path | bytes]],
             beside: Iterable[tuple[str, str]] = ()) -> list[tuple[str, str | bytes | Path]]:
    """What Nextflow needs, by name: the pipeline's file, what it emits, its test's samplesheet and
    its modules. `beside` goes after the emitted files: a run's zip has always had its README and
    report there, and the order is part of its bytes."""
    # Pinned public URLs, never anybody's samples: the file the `test` profile names, which
    # only the gate used to write, so a downloaded zip could not run its own test.
    tests = {} if test_profile_missing(pipeline) else form_of(pipeline).test_files(pipeline)
    return [(pipeline_file.FILENAME, artifact), (WORKFLOW, emit(pipeline)),
            ("nextflow.config", emit_config(pipeline)), *beside, *tests.items(), *modules]


def report_of(artifact: str, pipeline: Pipeline, *, name: str = "", made_on: date | None = None,
              fmt: Literal["html", "md"] = "html") -> str:
    """The pipeline report from the saved file's text and its pipeline. Without a date it is the
    same page whenever it is made, which is what a deterministic archive needs."""
    return build_report(ReportInputs(pipeline=pipeline, name=name,
                                     comeni_version=metadata.version("mendel-api"),
                                     made_on=made_on, pipeline_text=artifact), fmt)


def report(draft_id: str, *, name: str = "", made_on: date | None = None,
           fmt: Literal["html", "md"] = "html") -> str:
    """The kept pipeline's report, the page the bundle carries as `report.html`. Raises
    `KeyError` when nothing has been kept under this id."""
    artifact = _directory(draft_id) / pipeline_file.FILENAME
    if not artifact.is_file():
        raise KeyError(draft_id)
    text = artifact.read_text()
    return report_of(text, pipeline_file.load(artifact), name=name, made_on=made_on, fmt=fmt)


def archive(artifact: str, pipeline: Pipeline,
            modules: Iterable[tuple[str, Path | bytes]]) -> bytes:
    """The zip of one pipeline: its file, what it emits, and `modules` as (name, file), or
    (name, bytes) for a module that is generated rather than vendored (#487)."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zipped:
        beside = [("README.md", readme.render(pipeline)),
                  (readme.REPORT, report_of(artifact, pipeline))]
        for name, source in runnable(artifact, pipeline, modules, beside):
            _write(zipped, name, source.read_bytes() if isinstance(source, Path) else source)
    return buffer.getvalue()


def _write(archive: zipfile.ZipFile, name: str, data: str | bytes) -> None:
    """One entry, with a fixed timestamp so the same tree is the same archive.

    `1980-01-01` is the zero of the zip epoch — the value the format uses when it has nothing
    to say — rather than a date anybody should read as when this was built.

    **A `ZipInfo` is what makes it deterministic, not the date argument.** `writestr(name, data)`
    with a plain string builds its own `ZipInfo` from the clock; a `ZipInfo` constructed here
    already defaults to the epoch. The date is passed explicitly anyway, because a reader should
    not have to know that default to see what the guarantee is.
    """
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)
