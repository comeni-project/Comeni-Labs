"""One writer for every change to intent and facts (Part I.0 spec §5.1).

The person's click or edit, the chat model's reply and a stage's own handler all arrive as a
`DecisionChange` and are written here, through `services.decisions`, so there is one path and
one set of checks: an undeclared type, tool or parameter is refused with `MI0204`, a value a
measurement refuses with `MI0208`, and nothing is written for either. What each kind of change
does is its class's, in `change_kinds`."""

from mendel_authoring.decisions import ActorKind
from mendel_authoring.payloads import DecisionChange

from mendel_api.db import session_scope
from mendel_api.models import PipelineDraft
from mendel_api.services import decisions, registry
from mendel_api.services.change_kinds import handler


def _revision(draft_id: str) -> int:
    with session_scope() as db:
        return db.get(PipelineDraft, draft_id).decision_revision


def check(change: DecisionChange) -> None:
    """Refuse what names something undeclared, before anything moves (`MI0204`, `MI0208`)."""
    handler(change.kind).check(registry.stack(), change)


def retracts_something(draft_id: str, change: DecisionChange) -> bool:
    """Whether a retraction has anything to retract (review I5): one that does not is no change,
    and the waiting question is left exactly as it was."""
    return handler(change.kind).retracts(draft_id, change)


def apply(draft_id: str, change: DecisionChange, *, who: str,
          invocation: str | None = None) -> bool:
    """Write one change; whether the decisions moved. Retracting what is not there is no
    change (Review Focus 5 of plan A). `invocation`: the model call that made it, if one did."""
    before = _revision(draft_id)
    said = {"who": who, "actor_kind": ActorKind(change.actor)}
    heard = {"heard": change.heard, "heard_seq": change.heard_seq}
    if not handler(change.kind).apply(draft_id, change, registry.stack(), said=said, heard=heard,
                                      who=who, invocation=invocation):
        return False
    return _revision(draft_id) != before


def describe(change: DecisionChange) -> str:
    """The change in a person's words, for a receipt or a suggestion card."""
    return handler(change.kind).describe(registry.stack(), change)


def restore(draft_id: str, revisions: list[str], since: int, *, who: str) -> bool:
    """Take back changes (step 2, slice 3: Revoke): each subject as it stood at decision sequence
    `since`, written as the person's. Here beside `apply` so the one writer stays one; the
    values were checked when they were first written. Refused as a whole with `MI0233` if any
    changed again since."""
    return decisions.restore(draft_id, revisions, since, who=who)
