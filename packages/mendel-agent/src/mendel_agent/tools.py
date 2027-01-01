"""The engine's operations as tools: the context they run in, and the guard around each call.

A tool is `comeni_ai.agent.tools.Tool`, defined once in its module (`read`, `change`, `build`,
`data`, `ask`, `console`) and listed in the builder's description (`builder.py`); the in-process
agent and the MCP server run the same definitions through `run_guarded`.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from comeni_ai.agent.tools import Tool, ToolResult, Toolset, call, printable, spec_of
from pydantic import BaseModel

__all__ = ["Nothing", "Tool", "ToolContext", "ToolResult", "Toolset", "call", "printable",
           "run_guarded", "spec_of"]


@dataclass
class ToolContext:
    """Which draft a tool works on, who is acting, and the decisions' revision last read."""

    draft_id: str
    session_id: str | None
    who: str
    expected_revision: int
    call: Callable[[], str | None] = field(default=lambda: None, compare=False, repr=False)
    """The model call that asked for the tool running now, when a model did (`Subject`)."""
    builds: dict = field(default_factory=dict, compare=False, repr=False)
    """The pipelines built in this context, by what each was built from (#551): one turn's
    `resolve`, `read_pipeline` and `read_step` build once per state of the decisions."""


class Nothing(BaseModel):
    """No arguments."""


def run_guarded(tool: Tool, ctx: ToolContext, given: BaseModel) -> BaseModel:
    """Run a tool against the decisions as this agent last read them.

    **A write against a revision that moved is refused** (Review Focus 2): somebody (the person on
    the canvas, another agent) changed the decisions since this agent last read them. It reads
    again and decides again; their change stands. After a call the agent's revision is the
    decisions' own, except after a stale refusal, which it must answer by reading again."""
    from mendel_api.services import decisions

    if tool.writes and decisions.revision(ctx.draft_id) != ctx.expected_revision:
        raise ValueError("MI0201: the pipeline changed since you last read it; read it again "
                         "before changing it")
    try:
        # The check above is a fast refusal; the one that holds is each write's own, under the
        # draft's lock (`decisions.expecting`).
        with decisions.expecting(ctx.expected_revision if tool.writes else None):
            view = tool.run(ctx, given)
    except (ValueError, KeyError, LookupError) as refused:
        said = str(refused.args[0]) if refused.args else ""
        # **A tool refused after writing part of its change** has moved the revision itself:
        # the agent's next write is not stale for it.
        if not said.startswith("MI0201"):
            ctx.expected_revision = decisions.revision(ctx.draft_id)
        raise
    ctx.expected_revision = decisions.revision(ctx.draft_id)
    return view
