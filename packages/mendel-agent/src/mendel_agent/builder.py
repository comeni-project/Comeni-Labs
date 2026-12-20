"""The builder agent, described: its prompt, door, model, tools and commands (step 2 of the agent
rework), and what it says about its tool calls.

The loop is `comeni_ai.agent.loop.ComeniLoop`; nothing here runs a turn. `admit` is the door's
check: before every model call the record is read into `AgentRequest`, the declared payload, so a
field nobody declared fails here rather than reaching a model.
"""

import re
import typing
from collections.abc import Sequence
from pathlib import Path

from comeni_ai.agent.describe import AgentDescription
from comeni_ai.agent.events import Compacted, Event, Said, Text, ToolReturned
from comeni_ai.agent.tools import ToolResult, Toolset
from comeni_core.egress.agent import (
    AgentRequest,
    AgentToolResult,
    AgentTurn,
    AgentView,
    ConsoleView,
    Speaker,
)
from comeni_core.spell.marks import Mark
from mendel_api.authoring.types import AgentName
from mendel_api.db import session_scope
from mendel_api.models import PipelineAuthoringSession, PipelineDraft
from pydantic import BaseModel

from mendel_agent import ask, build, change, console, data, read
from mendel_agent.kinds import AgentKind, register
from mendel_agent.tools import run_guarded

BUILDER = AgentDescription(
    name="builder",
    who="builder-agent",
    door="builder_agent",
    purpose=("builder", "agent"),
    prompt_path=Path(__file__).with_name("prompt.md"),
    # v8 (step 2): the answer is plain text, so it streams; there is no `reply` tool.
    prompt_id="builder.agent.v8",
    prompt_version="v8",
    toolset=Toolset([*read.TOOLS, *data.TOOLS, *change.TOOLS, *build.TOOLS, *ask.TOOLS,
                     *console.TOOLS], runner=run_guarded),
)

_LABELS = {
    "list_vocabulary": "Read the registry's types and facts",
    "read_goal": "Read the goal", "read_pipeline": "Read the pipeline",
    "read_step": "Read the step {node}", "find_tools": "Looked for tools around {type_id}",
    "read_rules": "Read the rules for {role}", "read_facts": "Read the facts about your data",
    "what_is_needed": "Checked what is still needed", "want": "Asked for {type_id}",
    "have": "Noted {type_id}", "set_fact": "Noted {subject}",
    "choose_tool": "Chose {contract} for {type_id}", "exclude_tool": "Left {contract} out",
    "switch_role": "Switched {role}", "switch_input": "Switched {contract}'s {port} {state}",
    "set_value": "Set {name} to {value}", "keep_whole": "Kept {contract} whole",
    "undo": "Withdrew {kind} {subject}", "resolve": "Built the pipeline",
    "compile": "Compiled it to Nextflow", "ask": "Asked you",
    "name_pipeline": "Named it {name}",
}

_DOING = {
    "list_vocabulary": "Reading the registry's types and facts",
    "read_goal": "Reading the goal", "read_pipeline": "Reading the pipeline",
    "read_step": "Reading the step {node}", "find_tools": "Looking for tools around {type_id}",
    "read_rules": "Reading the rules for {role}", "read_facts": "Reading the facts about your data",
    "what_is_needed": "Checking what is still needed", "want": "Asking for {type_id}",
    "have": "Noting {type_id}", "set_fact": "Noting {subject}",
    "choose_tool": "Choosing {contract} for {type_id}", "exclude_tool": "Leaving {contract} out",
    "switch_role": "Switching {role}", "switch_input": "Switching {contract}'s {port} {state}",
    "set_value": "Setting {name} to {value}", "keep_whole": "Keeping {contract} whole",
    "undo": "Withdrawing {kind} {subject}", "resolve": "Building the pipeline",
    "compile": "Compiling it to Nextflow", "ask": "Asking you",
    "name_pipeline": "Naming it",
}
"""What each tool is doing while it runs (#504), beside what it did (`_LABELS`)."""


def label(name: str, arguments: dict, labels: dict[str, str] = _LABELS) -> str:
    try:
        return labels.get(name, name).format(**arguments)[:300]
    except (KeyError, IndexError, ValueError):
        return re.sub(r"\{[a-z_]+\}", "", labels.get(name, name)).strip()[:300]


def node_of(session_id: str, arguments: dict) -> str | None:
    """The step a tool call touched (#499): named by its `node`, or found by the tool's contract
    or the setting's name, **and only a step the pipeline last built has** (plan 2 review), so
    the link an answer carries is the engine's, never an id the model made up."""
    named, contract, setting = (arguments.get(k) for k in ("node", "contract", "name"))
    if not isinstance(named, str) and not contract and not setting:
        # Nothing to find a step by: the stored blueprint is not read (#552).
        return None
    with session_scope() as db:
        stored = db.get(
            PipelineDraft, db.get(PipelineAuthoringSession, session_id).draft_id).build
    pipeline = (stored or {}).get("pipeline") or {}
    steps = [s for s in pipeline.get("steps") or [] if isinstance(s, dict)]
    ids = {s.get("id") for s in steps}
    if isinstance(named, str):
        return named if named in ids else None
    if contract:
        return next((s["id"] for s in steps
                     if (s.get("module") or {}).get("contract_id") == contract), None)
    if setting:
        # A setting's name alone may be any step's: linked only when exactly one step has it.
        having = [s["id"] for s in steps
                  if any(x.get("name") == setting for x in s.get("settings") or [])]
        return having[0] if len(having) == 1 else None
    return None


def annotator(session_id: str):
    """The notes each tool event carries: what it is doing, what it did, and the step it
    touched (only on a result that worked)."""

    def annotate(name: str, arguments: dict, result: ToolResult | None) -> dict:
        if result is None:
            return {"label": label(name, arguments), "doing": label(name, arguments, _DOING)}
        note = {"label": label(name, arguments)}
        node = node_of(session_id, arguments) if result.ok else None
        if node:
            note["node"] = node
        return note

    return annotate


def _words(said: Said) -> str:
    """The person's words and what they pointed at with @, as the model reads them."""
    if not said.mentions:
        return said.text
    return f"{said.text}\n\n(Pointed at: {', '.join(said.mentions)})"


def person(said: Said) -> str:
    """The person's words as the model reads them, with what they pointed at and what Run →
    Console showed (#511)."""
    seen = said.extra.get("console")
    words = _words(said)
    if not seen:
        return words
    shell = f"\n\nThe run's shell, last lines:\n{seen['shell']}" if seen.get("shell") else ""
    return (f"{words}\n\n(On Run → Console, run {seen['run']}. What Nextflow printed, "
            f"last lines:\n{seen['console']}{shell})")


def request_of(events: Sequence[Event]) -> AgentRequest:
    """The record as the door's declared payload: the person's words and the agent's own, and
    each tool result with its typed view (a stub result has none)."""
    turns: list[AgentTurn] = []
    results: list[AgentToolResult] = []
    # **A summary stands in for what it covers**, here as in what is sent (`history`).
    summary = next((e for e in reversed(events) if isinstance(e, Compacted)), None)
    if summary is not None:
        turns.append(AgentTurn(speaker=Speaker.AGENT, content=summary.summary))
        events = [e for e in events if not isinstance(e, Compacted)
                  and not summary.first <= e.turn <= summary.last]
    for event in events:
        if isinstance(event, Said):
            seen = event.extra.get("console")
            turns.append(AgentTurn(speaker=Speaker.PERSON, content=_words(event),
                                   console=ConsoleView.model_validate(seen) if seen else None))
        elif isinstance(event, Text):
            turns.append(AgentTurn(speaker=Speaker.AGENT, content=event.text))
        elif isinstance(event, ToolReturned):
            results.append(AgentToolResult.model_validate({
                "tool": event.name, "ok": event.ok, "view": event.view,
                "refusal": event.refusal}))
    return AgentRequest(turns=turns, results=results)


def admit(events: Sequence[Event]) -> None:
    """The door's check, before every model call: raises if the record holds an undeclared
    field."""
    request_of(events)


def _reaches(annotation: object, mark: object, seen: set) -> bool:
    if typing.get_origin(annotation) is typing.Annotated:
        base, *metadata = typing.get_args(annotation)
        return mark in metadata or _reaches(base, mark, seen)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        if annotation in seen:
            return False
        seen.add(annotation)
        return any(_reaches(f.annotation, mark, seen) or mark in f.metadata
                   for f in annotation.model_fields.values())
    return any(_reaches(arg, mark, seen) for arg in typing.get_args(annotation))


SAMPLE_KINDS = frozenset(
    view.model_fields["kind"].default
    for view in typing.get_args(typing.get_args(AgentView)[0])
    if _reaches(view, Mark.SAMPLE, set()))
"""The tool views that can carry a person's sample names, found by their marks."""


def stored(event: Event) -> Event:
    """An event as the record keeps it. **Facts about a person's data are derived, never
    logged**: a result whose view can carry sample names is kept as its tool and whether it
    worked (the stub every old result becomes in history). The live turn still read it whole."""
    if isinstance(event, ToolReturned) and event.view \
            and event.view.get("kind") in SAMPLE_KINDS:
        return event.model_copy(update={"view": None})
    return event


def _subject(conversation_id: str):
    from mendel_agent.draft import DraftSubject

    return DraftSubject.of(conversation_id, BUILDER.who)


BUILDER_KIND = register(AgentKind(
    name=AgentName.BUILDER, title="the builder", description=BUILDER, kept=stored, admit=admit,
    person=person, request_of=request_of, subject=_subject))
"""The builder, as the conversation service sees it (forge plan, slice 0)."""
