"""A tool, described once: what it takes, what it returns, and what its result does to a turn.

The loop reads a tool's `outcome` and `card`; it never checks a tool's name. Which tools an
agent has is a `Toolset` value the agent's description builds, not a registry filled on import.
How a tool runs around its own call (a revision check, a lock) is the caller's `runner`.
"""

import hashlib
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, SerializeAsAny, ValidationError

from comeni_ai.agent.transport import ToolSpec


class Outcome(StrEnum):
    """What a tool's successful result does to the turn."""

    CONTINUES = "continues"
    ENDS_TURN = "ends_turn"
    ASKS = "asks"


class ToolFamily(BaseModel):
    """What a run of calls of this kind did, in a person's words: *read 3 steps*. `many` holds
    `{n}`; a family said once whatever the count gives the same words twice."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    one: str
    many: str


UNKNOWN = ToolFamily(name="other", one="used a tool", many="used {n} tools")
"""The family of a call to a tool this agent no longer has: never said to have changed anything."""


@dataclass(frozen=True)
class Tool:
    """One operation: its name, what it is for, its input, what runs it, whether it writes, what
    its result does to the turn, and the card it puts on the screen (if any). `done` and `doing`
    say what a call did and is doing, formatted with its arguments (*Read the step {node}*), and
    `family` how a run of them is summed up (audit 4, X10)."""

    name: str
    description: str
    input: type[BaseModel]
    run: Callable[[Any, BaseModel], BaseModel]
    writes: bool = False
    outcome: Outcome = Outcome.CONTINUES
    card: str | None = None
    done: str = field(default="", kw_only=True)
    doing: str = field(default="", kw_only=True)
    family: ToolFamily = field(default=UNKNOWN, kw_only=True)

    def said(self, arguments: dict, *, now: bool = False) -> str:
        """What a call with `arguments` did (or, `now`, is doing), its words filled in. A word
        it cannot fill is left out, never shown as `{node}`."""
        words = self.doing if now else self.done
        try:
            return words.format(**arguments)[:300]
        except (KeyError, IndexError, ValueError):
            return re.sub(r"\{[a-z_]+\}", "", words).strip()[:300]


class ToolResult(BaseModel):
    """One call's result as the model reads it: the tool, whether it worked, a typed view or a
    coded refusal."""

    model_config = ConfigDict(extra="forbid")

    tool: str
    ok: bool
    view: SerializeAsAny[BaseModel] | None = None
    refusal: str | None = None


Runner = Callable[[Tool, Any, BaseModel], BaseModel]
"""How a tool's `run` is called: the caller's guards around it. Raise a coded `ValueError` to
refuse."""


def _plain(tool: Tool, ctx: Any, given: BaseModel) -> BaseModel:
    return tool.run(ctx, given)


_DROPPED = {"title", "maxLength", "minLength", "maxItems", "minItems", "default"}
"""Schema keys the model need not read: titles repeat each property's name, and limits and
defaults are checked and applied when the call arrives, whatever the model sent."""


def _untitled(node):
    """The schema as the model reads it, small (walk 2026-11-15: the definitions are sent on every
    round of every turn): without `_DROPPED`, and a union of plain types as one type list."""
    if isinstance(node, dict):
        out = {k: _untitled(v) for k, v in node.items() if k not in _DROPPED}
        plain = out.get("anyOf")
        if isinstance(plain, list) and all(set(o) == {"type"} for o in plain):
            out.pop("anyOf")
            out["type"] = [o["type"] for o in plain]
        return out
    if isinstance(node, list):
        return [_untitled(v) for v in node]
    return node


def spec_of(tool: Tool) -> ToolSpec:
    """The tool as a model sees it: name, description, and its input's JSON schema."""
    return ToolSpec(name=tool.name, description=tool.description,
                    parameters=_untitled(tool.input.model_json_schema()))


class Toolset:
    """An agent's tools, in a fixed order, and how they run."""

    def __init__(self, tools: Iterable[Tool], runner: Runner = _plain) -> None:
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"two tools are called {tool.name}")
            if not (tool.done and tool.doing):
                raise ValueError(f"{tool.name} does not say what it did and is doing")
            self._tools[tool.name] = tool
        self.runner = runner

    def __iter__(self):
        return iter(self._tools.values())

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def facts(self, name: str) -> tuple[ToolFamily, bool]:
        """A call's family and whether it writes; `UNKNOWN` and `False` for a tool not here."""
        tool = self._tools.get(name)
        return (tool.family, tool.writes) if tool else (UNKNOWN, False)

    def shown(self, event: dict) -> dict:
        """A recorded event as the page reads it: a tool call with its family and whether it
        writes, from the tool, so nothing new is stored and an old conversation reads the same."""
        if event.get("kind") != "tool_call":
            return event
        family, writes = self.facts(str(event.get("name")))
        return {**event, "family": family.model_dump(), "writes": writes}

    def specs(self) -> list[ToolSpec]:
        return [spec_of(t) for t in self._tools.values()]

    def digest(self) -> str:
        """The tool definitions' digest, as each model call records it."""
        return hashlib.sha256(json.dumps([s.model_dump() for s in self.specs()],
                                         sort_keys=True).encode()).hexdigest()


def printable(name: str) -> str:
    """A tool name the model sent, safe to write back: letters, digits, `_`, `.` and `-` only."""
    return re.sub(r"[^\w.-]", "?", name)[:64] or "?"


def _said(failure: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc']) or 'arguments'}: {e['msg']}"
                     for e in failure.errors()[:3])


def _asked_for(missing: KeyError, arguments: object) -> bool:
    """Whether a missing key is something the model passed (an id it named), or a coded message.
    Any other `KeyError` is the engine's own bug, not a refusal."""
    key = str(missing.args[0]) if missing.args else ""
    if key[:2].isalpha() and key[2:6].isdigit():
        return True

    def values(item: object):
        if isinstance(item, dict):
            for inner in item.values():
                yield from values(inner)
        elif isinstance(item, list | tuple):
            for inner in item:
                yield from values(inner)
        else:
            yield str(item)

    return key in set(values(arguments))


def call(toolset: Toolset, ctx: Any, name: str, arguments: dict) -> ToolResult:
    """Run one tool. A tool that does not exist, arguments that do not fit, or a refusal (a coded
    `ValueError`, a `LookupError`, or a `KeyError` for something the model named) come back as
    `ok=False` with the reason; any other exception is raised to the loop."""
    tool = toolset.get(name)
    if tool is None:
        return ToolResult(tool=printable(name), ok=False,
                          refusal=f"there is no tool called {printable(name)}")
    try:
        given = tool.input.model_validate(arguments)
    except ValidationError as failure:
        return ToolResult(tool=name, ok=False, refusal=f"MI0204: {_said(failure)}")
    try:
        view = toolset.runner(tool, ctx, given)
    except (ValueError, KeyError, LookupError) as refused:
        if isinstance(refused, KeyError) and not _asked_for(refused, arguments):
            raise
        said = refused.args[0] if refused.args else type(refused).__name__
        return ToolResult(tool=name, ok=False, refusal=" ".join(str(said).split())[:500])
    return ToolResult(tool=name, ok=True, view=view)
