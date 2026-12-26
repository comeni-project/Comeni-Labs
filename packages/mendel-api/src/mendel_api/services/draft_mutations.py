"""One lock order and revision owner for authoring projections and checked saves."""

from datetime import UTC, datetime

from comeni_core.diagnostics import coded

from mendel_api.db import session_scope
from mendel_api.models import PipelineDraft


class Conflict(ValueError):
    """A valid save its version or an open conversation refuses."""


def lock(db, draft_id, *, expected_revision=None):
    draft = db.get(PipelineDraft, draft_id, with_for_update=True, populate_existing=True)
    if draft is None:
        raise KeyError(draft_id)
    if expected_revision is not None and expected_revision != draft.revision:
        raise Conflict(coded("MI0201", "this draft changed; reload before saving again"))
    return draft


def touch(db, draft):
    stamps = db.info.setdefault("draft_mutation_stamps", {})
    key = (draft.id, db.get_transaction())
    if stamps.get(key) != draft.revision:
        draft.revision += 1
        stamps[key] = draft.revision
    draft.updated_at = datetime.now(UTC)


def project(db, draft, graph, *, build, resolved_from: int | None = None):
    """The engine's build and its drawing, into the locked draft, marked current.
    `resolved_from` is the decision revision it was built from: **a build the decisions moved
    past is refused** (#463 review), never drawn as current over a newer change."""
    if resolved_from is not None and draft.decision_revision != resolved_from:
        raise ValueError(coded("MI0201", "the pipeline's decisions changed while it was being "
                                         "built; build it again"))
    dumped = graph.model_dump(mode="json")
    if dumped != draft.graph or build.identity != draft.build_identity:
        draft.graph = dumped
        draft.build_identity = build.identity
        touch(db, draft)
    # Written even when its identity is the same: where its steps are drawn may have moved.
    draft.build = build.model_dump(mode="json")
    draft.projection_revision = draft.decision_revision
    draft.projection_current = True


def save(draft_id, *, expected_revision, name):
    """A rename, checked against the revision the person saw."""
    with session_scope() as db:
        draft = lock(db, draft_id, expected_revision=expected_revision)
        if name != draft.name:
            draft.name = name
            touch(db, draft)
        return draft
