"""The builder's subject (forge plan, slice 0): a conversation is about a draft, and its turns
change the draft's decisions.

Before a turn: the decisions' sequence and `pipeline.yml` as last built. After it: a turn that
changed the decisions and then failed has the pipeline built again, and what the turn changed is
said as one `files_changed` card (step 2, slice 3).
"""

import difflib
import logging

from comeni_ai.agent.events import Card, TurnEnd
from sqlalchemy import select

from mendel_api.agent.kinds import Mark
from mendel_api.agent.tools import ToolContext
from mendel_api.db import session_scope
from mendel_api.models import PipelineAuthoringSession, PipelineDraft
from mendel_api.services import decisions

log = logging.getLogger(__name__)


class DraftSubject:
    def __init__(self, session_id: str, draft_id: str, who: str) -> None:
        self.session_id, self.draft_id, self.who = session_id, draft_id, who

    @classmethod
    def of(cls, conversation_id: str, who: str) -> "DraftSubject":
        with session_scope() as db:
            row = db.scalar(select(PipelineAuthoringSession).where(
                PipelineAuthoringSession.conversation_id == conversation_id))
            if row is None:
                raise KeyError(conversation_id)
            return cls(row.id, row.draft_id, who)

    def revision(self) -> int:
        return decisions.revision(self.draft_id)

    def tool_context(self, who: str) -> ToolContext:
        return ToolContext(draft_id=self.draft_id, session_id=self.session_id, who=who,
                           expected_revision=decisions.revision(self.draft_id))

    def annotate(self):
        from mendel_api.agent.builder import annotator

        return annotator(self.session_id)

    def before_turn(self) -> Mark:
        return Mark({"since": self._sequence(), "before": self.file()})

    def after_turn(self, sink, seq: int, mark: Mark, ended: TurnEnd) -> None:
        since = mark.data["since"]
        if ended is TurnEnd.FAILED and decisions.changes_since(self.draft_id, since, who=self.who):
            self._rebuild_after_failure()
        self._say_what_changed(sink, seq, since, mark.data["before"])

    def _sequence(self) -> int:
        with session_scope() as db:
            return db.get(PipelineDraft, self.draft_id).decision_sequence

    def file(self) -> str:
        """`pipeline.yml` as the pipeline last built reads (the session's blueprint, which the
        canvas draws); empty before anything was built or when it cannot be read."""
        from mendel_authoring.blueprint import Blueprint
        from mendel_compiler import pipeline_file

        with session_scope() as db:
            stored = db.get(PipelineAuthoringSession, self.session_id).blueprint
        if not stored:
            return ""
        try:
            return pipeline_file.dump(Blueprint.model_validate(stored).pipeline)
        except Exception:  # noqa: BLE001 — a file that cannot be read is shown as nothing
            log.warning("no pipeline.yml to show for %s", self.session_id, exc_info=True)
            return ""

    def _rebuild_after_failure(self) -> None:
        """A turn that changed the decisions and then failed built nothing after its change: the
        pipeline is built again, as after a person's change, so the canvas never shows a pipeline
        the decisions no longer describe. A build that fails is logged; the decisions stand."""
        from mendel_api.agent.direct import _rebuild

        try:
            _rebuild(self.session_id, self.draft_id, self.who)
        except Exception:  # noqa: BLE001 — the turn has already failed; this one is the log's
            log.warning("could not rebuild %s after a failed turn", self.session_id,
                        exc_info=True)

    def _say_what_changed(self, sink, seq: int, since: int, before: str) -> None:
        """**What the turn changed** (step 2, slice 3): the agent's changes to the decisions, each
        with its state before and after, and `pipeline.yml` before and after, as one card.
        Nothing when it changed nothing."""
        changed = decisions.changes_since(self.draft_id, since, who=self.who)
        if not changed:
            return
        after = self.file()
        lines = list(difflib.ndiff(before.splitlines(), after.splitlines()))
        sink.emit(Card(turn=seq, card="files_changed", body={
            "since": since, "changes": changed, "before": before, "after": after,
            "added": sum(1 for line in lines if line.startswith("+ ")),
            "removed": sum(1 for line in lines if line.startswith("- "))}))
