"""The database fixture the builder's tests share."""

from typing import NamedTuple

import pytest
from mendel_api.db import session_scope

from mendel_api_tests.database import truncate

HISAT2 = "nf-core/hisat2/align@2.2.2"


@pytest.fixture
def clean():
    """Every table a builder session and its draft touch, in one statement — `clean_invocations`'s
    reason, extended. Each foreign key here is `RESTRICT`."""
    tables = ("ai_invocation, agent_event, agent_turn, pipeline_authoring_session, "
              "agent_conversation, "
              "forge_proposal_event, forge_proposal_revision, forge_proposal_item, "
              "forge_proposal_sample, forge_proposal_piece, forge_test_run, forge_pull_request, "
              "forge_proposal, pipeline_draft, gate_run")
    with session_scope() as session:
        session.execute(truncate(f"TRUNCATE TABLE {tables}"))
    yield


class Case(NamedTuple):
    session_id: str
    draft_id: str


def built(name: str = "rnaseq", goal=None) -> Case:
    """**A draft as the app makes one**: a conversation, the goal recorded, and the engine's build.
    The example RNA-seq goal unless another is given. The one way a test gets a built draft."""
    from mendel_agent import direct, loop
    from mendel_api.services import decisions, drafts
    from mendel_resolver.goal import Goal
    from support.example import example_mapping

    draft_id = drafts.create(name, "ana")
    session_id = loop.start_session(draft_id, who="ana")
    decisions.import_goal(draft_id, goal or Goal.model_validate(example_mapping()), who="ana")
    direct._rebuild(session_id, draft_id, "ana")
    return Case(session_id, draft_id)


@pytest.fixture
def authoring_case(clean) -> Case:
    """A conversation whose pipeline is built: the example goal recorded and resolved, a turn
    said and answered, as the agent's loop leaves one."""
    from mendel_agent import loop

    case = built()
    loop.add_person_turn(case.session_id, "gene counts from my reads")
    return case
