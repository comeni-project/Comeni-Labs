"""An analysis's build: the only way to its pipeline (audit 1, 2026-12-19).

The engine's answer is stored once, on the draft. The canvas, the preview, the saved file, the
compiled Nextflow and the report read it here, so what is shown is what is saved and what runs.

A draft drawn through the API, with no conversation, has no stored build: its drawing is resolved
into one here, the one place that happens, until drawn drafts go (plan, Task 13).
"""

from collections.abc import Mapping

from comeni_core.artifact.about import RegistryNote, about_of
from comeni_core.artifact.build import Build
from comeni_core.artifact.pipeline import AiChoice, Pipeline, Step
from comeni_core.diagnostics import coded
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


def steps(draft_id: str) -> list[Step]:
    """The built pipeline's steps; empty when the engine has built nothing yet."""
    build = current(draft_id)
    return list(build.pipeline.steps) if build is not None else []


def built(draft_id: str) -> bool:
    """Whether the engine has built this analysis."""
    return current(draft_id) is not None


def place(draft_id: str, placed: Mapping[str, tuple[int, int]]) -> None:
    """Where each step is drawn, kept on the build **under the draft's lock**, so a newer build
    another session put is kept, with this placement. Moving a picture changes no pipeline."""
    with session_scope() as db:
        draft = draft_mutations.lock(db, draft_id)
        build = stored(draft)
        if build is None:
            return
        draft.build = build.model_copy(update={"placed": dict(placed)}).model_dump(mode="json")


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


def outdated() -> str:
    return coded("MI0201", "the selected facts changed; resolve the corrected pipeline before "
                           "keeping it")
