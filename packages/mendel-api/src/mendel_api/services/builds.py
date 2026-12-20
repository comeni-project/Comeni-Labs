"""An analysis's build: the only way to its pipeline (audit 1, 2026-12-19).

The engine's answer is stored once, on the draft. The canvas, the preview, the saved file, the
compiled Nextflow and the report read it here, so what is shown is what is saved and what runs.

A draft drawn through the API, with no conversation, has no stored build: its drawing is resolved
into one here, the one place that happens, until drawn drafts go (plan, Task 13).
"""

from comeni_core.artifact.about import RegistryNote, about_of
from comeni_core.artifact.build import Build
from comeni_core.artifact.pipeline import AiChoice, AiProvenance, Pipeline
from comeni_core.diagnostics import coded
from comeni_core.plan.draft import DraftGraph, DraftProvenance
from mendel_authoring.drawing import drawn

from mendel_api.db import session_scope
from mendel_api.models import PipelineDraft
from mendel_api.services import draft_mutations, registry


def stored(draft: PipelineDraft) -> Build | None:
    """The build on a draft's row, or `None` when the engine has built nothing for it."""
    return Build.model_validate(draft.build) if draft.build else None


def current(draft_id: str) -> Build | None:
    """This analysis's build. `KeyError` for an unknown draft."""
    with session_scope() as db:
        draft = db.get(PipelineDraft, draft_id)
        if draft is None:
            raise KeyError(draft_id)
        return stored(draft)


def put(draft_id: str, build: Build, *, resolved_from: int, profile=None) -> None:
    """The engine's new build, with the drawing made from it, in one write. Refused when the
    decisions moved while it was being built (`MI0201`): it is never put over a newer change."""
    with session_scope() as db:
        draft = draft_mutations.lock(db, draft_id)
        draft_mutations.project(db, draft, drawn(build, profile), build=build,
                                resolved_from=resolved_from)


def document(draft_id: str, build: Build) -> Pipeline:
    """The build as its file reads: the pipeline, with what is known beside it. What the builder
    agent chose and whether each was reviewed, and the registry release followed, are recorded and
    change nothing that was built."""
    from mendel_api.services import registry_releases, session

    stack = registry.stack()
    followed = registry_releases.status()
    note = RegistryNote(release=followed.using, signature=followed.signature or "not applicable")
    return build.pipeline.model_copy(update={
        "ai_choices": [AiChoice(node=c["node"], what=c["what"], reviewed=c["reviewed"])
                       for c in session.ai_choices_for_draft(draft_id)],
        "about": about_of(build.pipeline, stack.tools, stack.vocabulary, note)})


def moved(build: Build) -> bool:
    """Whether the tools changed since this was built. Its file would pin one version of them and
    sit beside the code of another."""
    return build.registry != registry.digest()


def from_drawing(graph: DraftGraph, *, provenance: DraftProvenance | None, goal=None, by: str = "",
                 ai: AiProvenance | None = None) -> Build:
    """A build of a pipeline drawn by hand. `MD0225` refuses a drawing that says a model settled
    something when no model was there."""
    from mendel_compiler import locate
    from mendel_resolver.materialise import goal_of, ir_of

    stack = registry.stack()
    pipeline = Pipeline.of(
        ir_of(graph, stack, by=by, provenance=provenance, goal=goal), stack.routing,
        stack.vocabulary, stack.measurements, stack.paths, goal=goal or goal_of(graph, stack),
        ai=ai, locators=locate.locators(stack.paths))
    return Build(registry=registry.digest(), order=[s.id for s in pipeline.steps],
                 pipeline=pipeline)


def outdated() -> str:
    return coded("MI0201", "the selected facts changed; resolve the corrected pipeline before "
                           "keeping it")
