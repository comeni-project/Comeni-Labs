"""A gated pipeline directory, uploaded and content-addressed.

**Wiener owns what it runs** — §12. The browser is the courier, so nothing here reads a path
the client chose and nothing here reaches back into Mendel's storage.
"""

import hashlib
import io
import re
import secrets
import shutil
import zipfile
from pathlib import Path

from comeni_core import yaml_strict
from comeni_core.artifact.bundle import CONFIG, Bundle
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.diagnostics import coded
from pydantic import ValidationError

from wiener_api.settings import settings


def _digest_of_tree(root: Path) -> tuple[str, int]:
    """Over the SORTED (relative path, sha256) pairs, not over the zip.

    Two uploads of the same tree must agree even when the archives differ byte for byte —
    zip carries timestamps, ordering and compression choices that say nothing about content.
    Same argument as `digest_of_directory` in the resolver, and the same shape.
    """
    running, size = hashlib.sha256(), 0
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        data = path.read_bytes()
        size += len(data)
        running.update(str(path.relative_to(root)).encode())
        running.update(hashlib.sha256(data).digest())
    return f"sha256:{running.hexdigest()}", size


def admit(bundle: bytes) -> tuple[str, str, int, str]:
    """Unpack an uploaded pipeline directory, content-address it and say which pipeline it runs
    (`run_identity`). A refused upload (`ValueError`: a member that escapes, files altered since
    the pipeline was saved) leaves nothing on disk."""
    artifact_id = secrets.token_hex(16)
    try:
        digest, size = _unpack(bundle, settings.artifact_root / artifact_id)
        _kept(artifact_id, readable_pipeline(artifact_id))  # refused at upload, not at launch
        return artifact_id, digest, size, run_identity(artifact_id)
    except ValueError:
        shutil.rmtree(settings.artifact_root / artifact_id, ignore_errors=True)
        raise


def _unpack(bundle: bytes, root: Path) -> tuple[str, int]:
    root.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        for member in archive.infolist():
            # A zip may name `../../etc/passwd`, and `extractall` on some versions will write
            # it. The upload is authenticated by nothing in W1 (§12.1), so the check is here
            # rather than trusted to the caller.
            target = (root / member.filename).resolve()
            if not target.is_relative_to(root.resolve()):
                raise ValueError(f"archive member escapes the artifact directory: "
                                 f"{member.filename!r}")
        archive.extractall(root)
    return _digest_of_tree(root)


class Altered(ValueError):
    """The files that would run are not the ones the pipeline was saved with."""


def run_identity(artifact_id: str) -> str:
    """Which pipeline this artifact runs, worked out from the files held here
    (`comeni_core.artifact.bundle`). Mendel reports the same for what it saved, so a page can say
    whether a run ran an analysis's kept file as it stands. Not the key from a run to its analysis:
    the upload names that (keys and one source).

    **Refused when its `pipeline.yml` names another** (`MW0109`): the workflow or a tool's code
    was changed after the pipeline was saved, and it is not what the file says it is. A file that
    names none, such as a tool's test or a pipeline from before 0.0.5, is taken as it is."""
    root = settings.artifact_root / artifact_id
    held = Bundle.in_directory(root)
    pipeline = pipeline_of(artifact_id)
    said = pipeline.emitted.runs if pipeline is not None and pipeline.emitted is not None else None
    if said is not None and said != held.identity:
        raise Altered(coded("MW0109", "the workflow or a tool's code was changed after this "
                                      "pipeline was saved; save it again and send that"))
    return held.identity


_PIPELINES: dict[Path, Pipeline] = {}
"""Pipelines read, by path, oldest dropped first past 64 (#568)."""


def pipeline_path(artifact_id: str) -> Path:
    """Where an artifact's `pipeline.yml` is held."""
    return settings.artifact_root / artifact_id / "pipeline.yml"


def pipeline_text(artifact_id: str) -> str:
    """The artifact's `pipeline.yml`, verbatim, for a report to attach."""
    return pipeline_path(artifact_id).read_text()


def readable_pipeline(artifact_id: str) -> Pipeline | None:
    """The artifact's pipeline at upload: `None` only when it has no `pipeline.yml`; one that
    cannot be read even after upgrading is refused (`MW0114`), naming fields, never values.
    It was read as no pipeline, so its run sheet came out empty and the drift check was skipped
    (audit 5)."""
    path = pipeline_path(artifact_id)
    if not path.exists():
        return None
    try:
        return Pipeline.model_validate(yaml_strict.load(path))
    except ValidationError as unreadable:
        said = "; ".join(
            str(error["ctx"]["error"]) if "MD0207" in str(error.get("ctx", {}).get("error", ""))
            else f"{'.'.join(map(str, error['loc'])) or 'the file'}: {error['msg']}"
            for error in unreadable.errors(include_input=False, include_url=False))
    except Exception as unreadable:  # noqa: BLE001 — YAML that does not parse at all
        mark = getattr(unreadable, "problem_mark", None)
        said = type(unreadable).__name__ + (f" at line {mark.line + 1}" if mark else "")
    raise ValueError(coded("MW0114", f"this bundle's pipeline.yml cannot be read: {said}"))


def pipeline_of(artifact_id: str) -> Pipeline | None:
    """The artifact's pipeline, or `None` when there is none it can read. An upload with an
    unreadable one is refused (`readable_pipeline`); this tolerates one stored before that, so
    it is not a reason to refuse a run or lose its trace (audit 4, X17).

    **Read once per artifact** (#568): an artifact never changes after upload, and the run's
    polled views parsed it on every request. Only a pipeline that was read is kept."""
    path = pipeline_path(artifact_id)
    if (kept := _PIPELINES.get(path)) is not None:
        return kept
    try:
        return _kept(artifact_id, readable_pipeline(artifact_id))
    except ValueError:
        return None


def _kept(artifact_id: str, pipeline: Pipeline | None) -> Pipeline | None:
    """Keep a pipeline that was read, oldest dropped first past 64."""
    if pipeline is not None:
        if len(_PIPELINES) >= 64:
            _PIPELINES.pop(next(iter(_PIPELINES)))
        _PIPELINES[pipeline_path(artifact_id)] = pipeline
    return pipeline


SUPPLIED_BY_WIENER = frozenset({"outdir"})
"""Nulls in the artifact that are **site facts Wiener fills**, not questions for a laboratory.

`outdir` arrived on 2026-08-30 with `publishDir`. It is emitted `= null` exactly as `input` is —
the artifact must not name a destination — so `declared_holes` picked it up and the run sheet
would have asked a person to type a path into the API.

**That is worse than an odd field.** `docs/design/wiener.md` §12's whole shape is that the
browser posts an artifact and Wiener reads the artifact's own holes back out; a hole that is
really a server's own business turns into a client-supplied filesystem path, which is the thing
invariant 15 exists to prevent on Mendel's side and the thing `work_dir`'s docstring refuses on
this one. Wiener already knows where the run's directory is, and passes `--outdir` itself.

**A set rather than a special case**, because the next site fact emitted as a null belongs here
too and should not need this argument made again.
"""


def input_shape(artifact_id: str) -> tuple[str, list[str]]:
    """How `params.input` should be asked for: `("direct", [])` or `("samplesheet", columns)`.

    ═══ THE ONE HOLE WHOSE NAME DOES NOT SAY WHAT IT WANTS ═══════════════════════════════════

    **Two same-type channels work here by construction and needed nothing.** `declared_holes`
    reads the artifact's *nulls*, so `params.gtf` and `params.gtf_2` are two nulls, the run
    sheet asks for two files, and this side never had to learn what a channel is.

    **The samplesheet does not.** `params.input` is **one null whether it is a fastq glob or a
    CSV path**, so without this the run sheet asks the same question either way — somebody
    answers with the wrong kind of thing, the run fails inside Nextflow minutes later, and the
    one place that could have said so is the form that asked.

    `wiener_api.services.artifacts` already loads the artifact with `Pipeline.model_validate`
    for `run_identity`, so this is **one field access away** — small precisely because
    `docs/design/wiener.md` §12's design already put the artifact in the right place: the
    browser posts it and Wiener reads its holes back out.

    **Two independent arguments reached one design**, and that is worth recording rather than
    leaving as a coincidence. Plan 5B §5.2 made `input_form` an enum because prose in the
    artifact would have been a fifteenth free-text field on the egress surface; this section
    needs the same enum because a form cannot ask for a table it has not been told about. The
    egress boundary and the run sheet wanted the same field for unrelated reasons.

    Returns the raw `str` rather than importing Mendel's `InputForm`: `wiener-api` depends on
    `comeni-core` for the artifact and nothing else, and a shared enum here would make Wiener's
    generated client move whenever Mendel's plan package does.
    """
    pipeline = pipeline_of(artifact_id)
    if pipeline is None:
        # Same posture as `run_identity`: an artifact with no readable `pipeline.yml` is a
        # thing somebody uploaded, and refusing to describe it is worse than saying nothing.
        return ("direct", [])
    columns = sorted(
        column
        for channel in pipeline.channels
        if channel.grain.value == "sample"
        for column in channel.columns
    )
    # Each row names its unit, such as a lane, where a sample may span several rows (#466).
    if any(channel.units for channel in pipeline.channels):
        columns.append("unit")
    return (pipeline.input_form.value, columns)


def optional_columns(artifact_id: str) -> list[str]:
    """The file columns a row may leave blank (#466): a second file whose absence is a fact,
    single-end reads where pairing varies."""
    pipeline = pipeline_of(artifact_id)
    if pipeline is None:
        return []
    blank = {f.column for f in pipeline.sheet_facts if f.from_row is not None}
    # A one-lane sample may leave its unit blank (#466).
    if any(channel.units for channel in pipeline.channels):
        blank.add("unit")
    return sorted(blank)


def input_facts(artifact_id: str) -> list[dict]:
    """The samplesheet's fact columns (#466): each with its kind, allowed values and bounds,
    whether a row must fill it and whether a blank is measured, so the run sheet can ask for it
    the way the pipeline will check it."""
    pipeline = pipeline_of(artifact_id)
    if pipeline is None:
        return []
    return [{"column": f.column, "kind": f.kind.value, "values": list(f.values),
             "minimum": f.minimum, "maximum": f.maximum, "required": f.required,
             "auto": f.auto, "why": f.why.reason} for f in pipeline.sheet_facts]


def input_tables(artifact_id: str) -> list[dict]:
    """Each study input supplied as a table of several items (#466): its param, the name its
    rows take on a sample, its file columns, and the item facts a step selects on (a row may
    leave one blank, and then no step selecting on it reads that row).
    The run sheet composes it as it composes the samplesheet, and the launcher writes it as a
    CSV in the workdir."""
    pipeline = pipeline_of(artifact_id)
    if pipeline is None:
        return []
    return [{"param": c.param, "name": c.table.name, "columns": list(c.table.columns),
             "facts": list(c.table.facts)}
            for c in pipeline.channels if c.table is not None]


def optional_holes(artifact_id: str) -> set[str]:
    """The holes a run may leave empty (#460): the params of the channels the artifact marks
    optional. Read from the artifact, so Wiener never learns what a contract is; the pipeline's
    own ternary passes the empty placeholder when a run sends `""`."""
    pipeline = pipeline_of(artifact_id)
    if pipeline is None:
        return set()
    return {channel.param for channel in pipeline.channels if channel.optional}


def run_rules(artifact_id: str) -> list[dict]:
    """The constraints only a run can settle, as the pipeline's params, for the run sheet to
    check before sending. The pipeline checks them again at its start."""
    pipeline = pipeline_of(artifact_id)
    if pipeline is None:
        return []
    rules = [rule.model_dump(mode="json") for step in pipeline.steps for rule in step.run_rules]
    return [r for n, r in enumerate(rules) if r not in rules[:n]]


def declared_holes(artifact_id: str) -> set[str]:
    """The parameters this artifact says only the laboratory can supply.

    **The artifact is the schema for a submission.** Mendel emits every value it can justify
    and a placeholder — `= null` — for every value it cannot: `params.input` is the one
    invariant 15 names, and `fasta` and `gtf` are emitted exactly the same way because a
    `Goal` says *`have: genome.fasta`*, a type rather than a file. So a run supplies precisely
    the nulls, and Wiener can check that without knowing anything about the pipeline.

    Only the **top-level** `params` block is read. A profile that assigns `params.fasta` is
    *filling* a hole, not declaring one — which is what the artifact's own `test` profile does.

    `SUPPLIED_BY_WIENER` is subtracted: a null that is a *site* fact is this server's business,
    not a question for anybody.
    """
    config = settings.artifact_root / artifact_id / CONFIG
    if not config.is_file():
        return set()

    text = config.read_text()
    start = None
    for match in re.finditer(r"^params\s*\{", text, re.MULTILINE):
        start = match.end()
        break
    if start is None:
        return set()

    depth, end = 1, start
    while end < len(text) and depth:
        depth += {"{": 1, "}": -1}.get(text[end], 0)
        end += 1

    nulls = set(re.findall(r"^\s*(\w+)\s*=\s*null\s*$", text[start:end - 1], re.MULTILINE))
    return nulls - SUPPLIED_BY_WIENER
