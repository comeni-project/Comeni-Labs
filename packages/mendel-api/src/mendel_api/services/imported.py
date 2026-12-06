"""A saved `pipeline.yml` opened again as an analysis (#521).

**Its decisions, with who made them, and the file itself when nothing moved.** The decisions
become the draft's, each the person's or the model's as the file says, so a model's choice
stays tier 4 and flagged. They are built once with today's registry; if that build runs the same
tools at the same digests with the same values, the uploaded text is kept verbatim and its
modules staged, so the bundle runs the file as it was saved. Otherwise nothing is kept and the
differences are named: running a file whose pinned modules this machine does not hold would not
be running that file.
"""

from typing import NamedTuple

import yaml
from comeni_core import yaml_strict
from comeni_core.artifact.pipeline import Pipeline
from comeni_core.plan.draft import DraftGraph
from mendel_compiler import pipeline_file, staging
from mendel_resolver.measure_steps import steps_for
from pydantic import ValidationError

from mendel_api.db import session_scope
from mendel_api.models import PipelineAuthoringSession, PipelineDraft
from mendel_api.services import decisions, drafts, registry

LIMIT = 2 * 1024 * 1024
"""The largest file taken, in characters: far above any real pipeline file."""


class Refused(ValueError):
    """The text is not a pipeline file this installation can read."""


class Imported(NamedTuple):
    draft_id: str
    session_id: str
    kept: bool
    differences: list[str]


def parse(text: str) -> Pipeline:
    """The file, strictly: a repeated key or a model-level finding is refused with its code."""
    if len(text) > LIMIT:
        raise Refused(f"this file is larger than {LIMIT // (1024 * 1024)} MiB, so it is not a "
                      "pipeline file")
    try:
        data = yaml_strict.loads(text)
    except yaml.YAMLError as broken:
        raise Refused(f"this is not readable YAML: {str(broken).splitlines()[0]}") from None
    if not isinstance(data, dict):
        raise Refused("this is not a pipeline file: it has no `intent:` or `steps:`")
    try:
        return Pipeline.model_validate(data)
    except ValidationError as refused:
        first = refused.errors()[0]
        raise Refused(f"this pipeline file cannot be read here: {first['msg']}") from None


def _name(pipeline: Pipeline, given: str) -> str:
    """The name sent with the file, or what it makes, as the vocabulary names it."""
    if given.strip():
        return given.strip()[:200]
    if not pipeline.intent.want:
        return "Opened from a file"
    first = pipeline.intent.want[0]
    named = registry.stack().vocabulary.names.get(first, first)
    return named[:1].upper() + named[1:]


def _rebuilt(draft_id: str, session_id: str, who: str) -> tuple[Pipeline | None, str]:
    """The decisions built once, as the builder builds them, and why not if they do not."""
    from mendel_authoring.blueprint import Blueprint

    from mendel_api.agent.build import resolve
    from mendel_api.agent.tools import Nothing, ToolContext

    view = resolve(ToolContext(draft_id=draft_id, session_id=session_id, who=who,
                               expected_revision=decisions.revision(draft_id)), Nothing())
    with session_scope() as db:
        row = db.get(PipelineAuthoringSession, session_id)
        if view.unbuilt or not row.blueprint:
            return None, view.unbuilt or "nothing is built"
        return Blueprint.model_validate(row.blueprint).pipeline, ""


def _keep(draft_id: str, text: str, saved: Pipeline) -> None:
    """The uploaded text verbatim, its modules beside it, recorded as kept against the graph
    just built: the same files `drafts.keep` leaves, with the file's own words."""
    stack = registry.stack()
    out = drafts._output_root() / draft_id
    out.mkdir(parents=True, exist_ok=True)
    (out / pipeline_file.FILENAME).write_text(text)
    staging.stage(saved, stack.modules, out, measuring=steps_for(stack.inspection, stack.registry))
    with session_scope() as db:
        graph = DraftGraph.model_validate(db.get(PipelineDraft, draft_id).graph)
    drafts._record_kept(draft_id, drafts.fingerprint(graph), saved.content_digest())


def open_file(text: str, *, name: str = "", who: str) -> Imported:
    from mendel_api.agent import loop

    saved = parse(text)
    draft_id = drafts.create(DraftGraph(), _name(saved, name), who)
    session_id = loop.start_session(draft_id, who=who)
    decisions.import_goal(draft_id, saved.goal, who=who, keep_authors=True)
    rebuilt, unbuilt = _rebuilt(draft_id, session_id, who)
    if rebuilt is None:
        return Imported(draft_id, session_id, False,
                        [f"it does not build with the tools here: {unbuilt}"])
    moved = pipeline_file.differences(saved, rebuilt)
    if not moved:
        _keep(draft_id, text, saved)
    return Imported(draft_id, session_id, not moved, moved)
