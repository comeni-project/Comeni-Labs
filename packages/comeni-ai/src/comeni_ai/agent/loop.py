"""`ComeniLoop`: Comeni's own agent backend.

One turn: rebuild the messages from the record, call the model (streaming its text), run each
tool it called, emit events, and repeat until a tool's outcome, a reply with no tool calls, a
stop, a limit or a failure ends the turn. The loop reads each tool's `outcome` and `card`; it
never checks a tool's name. It stores nothing: every event goes to the caller's `Sink`.
"""

import logging
import re
import time
from collections.abc import Callable, Sequence
from typing import Any

from comeni_ai.agent.events import (
    Card,
    Ended,
    Event,
    Said,
    Text,
    ToolCalled,
    ToolReturned,
    TurnEnd,
    Used,
)
from comeni_ai.agent.history import messages as history
from comeni_ai.agent.sink import Controls, Sink
from comeni_ai.agent.tools import Outcome, ToolResult, Toolset, call
from comeni_ai.agent.transport import AgentReply, AgentTransport

log = logging.getLogger(__name__)

TRIES = 3
"""The most times one model call is sent when the provider fails in a way that passes (#557)."""

Record = Callable[[list[dict], AgentReply | None, str | None], None]
"""Called once per model call, tries included: what was sent, the reply, the failure code."""

Annotate = Callable[[str, dict, Any], dict]
"""The caller's notes on a tool event: (name, arguments, result or None) → a small dict."""


DECLINED = "the person declined this change"
"""What a held change's result says when the person denies it (*Ask first*)."""


class _Stopped(Exception):
    """Raised inside streaming when the person stops the turn."""


def code_of(failure: Exception) -> str:
    found = re.match(r"(M[A-Z]\d{4})", str(failure))
    return found.group(1) if found else "MA0007"


def said_of(failure: Exception) -> str:
    """What the person reads when the model fails: a reached limit says so and when it resets."""
    if code_of(failure) == "MA0010":
        detail = str(failure).split(": ", 1)[-1]
        return f"{detail[:1].upper()}{detail[1:]}. Try again then."
    return "The AI did not answer. Try again."


class ComeniLoop:
    def __init__(self, transport: AgentTransport, access: Any, toolset: Toolset, *,
                 max_steps: int, max_tokens: int, cache_key: str | None = None,
                 window: int | None = None, record: Record | None = None,
                 annotate: Annotate | None = None,
                 admit: Callable[[Sequence[Event]], None] | None = None,
                 person: Callable[[Said], str] | None = None,
                 ask_first: bool = False,
                 wait: Callable[[float], None] = time.sleep) -> None:
        self.transport, self.access, self.toolset = transport, access, toolset
        self.max_steps, self.max_tokens = max_steps, max_tokens
        self.cache_key, self.window = cache_key, window
        self.record = record or (lambda sent, reply, failure: None)
        self.annotate = annotate or (lambda name, arguments, result: {})
        self.admit = admit or (lambda events: None)
        self.person = person
        self.ask_first = ask_first
        self.wait = wait

    def _messages(self, system: str, events: Sequence[Event]) -> list[dict]:
        self.admit(events)
        if self.person is None:
            return history(system, events)
        return history(system, events, person=self.person)

    def _converse(self, sent: list[dict], on_delta) -> AgentReply:
        for attempt in range(1, TRIES + 1):
            try:
                reply = self.transport.converse(self.access, sent, self.toolset.specs(),
                                                cache_key=self.cache_key, on_delta=on_delta)
            except _Stopped:
                raise
            except Exception as failure:
                self.record(sent, None, code_of(failure))
                if attempt == TRIES or not getattr(failure, "transient", False):
                    raise
                self.wait(float(2 ** (attempt - 1)))
                continue
            self.record(sent, reply, None)
            return reply
        raise AssertionError("unreachable")  # pragma: no cover

    def _run_one(self, turn: int, ctx: Any, called: ToolCalled, emit) -> ToolResult | None:
        """Run one call and record its result; `None` when the engine failed, already recorded."""
        try:
            result = call(self.toolset, ctx, called.name, called.arguments)
            note = self.annotate(called.name, called.arguments, result)
        except Exception:  # noqa: BLE001 — a turn never stays pending on an engine error
            # **Failed, not left waiting** (#463 review): an error that is no coded refusal (a
            # lost connection, a bug) ends the turn so the page offers Retry. The error goes to
            # the log, never to the chat or the model.
            log.exception("agent turn %s stopped in tool %s", turn, called.name)
            emit(ToolReturned(turn=turn, call_id=called.call_id, name=called.name, ok=False,
                              refusal="MI0220"))
            return None
        view = result.view.model_dump(mode="json") if result.view is not None else None
        emit(ToolReturned(turn=turn, call_id=called.call_id, name=result.tool, ok=result.ok,
                          view=view, refusal=result.refusal, note=note))
        return result

    def run_turn(self, turn: int, system: str, events: Sequence[Event], ctx: Any, sink: Sink,
                 controls: Controls, *, resume: bool | None = None) -> TurnEnd:
        """Answer turn `turn`. With `resume`, it goes on from a turn that waited on the person
        (*Ask first*): the calls it held are run (`True`) or declined (`False`) first."""
        record: list[Event] = list(events)

        def emit(event: Event) -> None:
            record.append(event)
            sink.emit(event)

        def end(reason: TurnEnd, code: str | None = None, text: str = "") -> TurnEnd:
            emit(Ended(turn=turn, reason=reason, code=code, text=text))
            return reason

        if resume is not None:
            answered = {e.call_id for e in record if isinstance(e, ToolReturned) and e.turn == turn}
            held = [e for e in record if isinstance(e, ToolCalled) and e.turn == turn
                    and e.call_id not in answered]
            for called in held:
                if not resume:
                    emit(ToolReturned(turn=turn, call_id=called.call_id, name=called.name,
                                      ok=False, refusal=DECLINED))
                elif self._run_one(turn, ctx, called, emit) is None:
                    return end(TurnEnd.FAILED, "MI0220",
                               "Something went wrong while the agent worked. Try again.")

        spent = 0
        for _ in range(self.max_steps):
            if controls.stopped():
                return end(TurnEnd.STOPPED)
            written: list[str] = []

            def on_delta(text: str, written: list[str] = written) -> None:
                written.append(text)
                sink.delta(turn, text)
                if controls.stopped():
                    raise _Stopped

            try:
                reply = self._converse(self._messages(system, record), on_delta)
            except _Stopped:
                if written:
                    emit(Text(turn=turn, text="".join(written)))
                return end(TurnEnd.STOPPED)
            except Exception as failure:  # noqa: BLE001 — every provider failure ends the turn coded
                return end(TurnEnd.FAILED, code_of(failure), said_of(failure))
            if reply.text:
                emit(Text(turn=turn, text=reply.text))
            if reply.usage is not None:
                usage = reply.usage
                emit(Used(turn=turn, input=usage.input_tokens, output=usage.output_tokens,
                          cached=usage.cached_tokens, window=self.window))
                spent += (usage.input_tokens or 0) + (usage.output_tokens or 0)
            if not reply.calls:
                return end(TurnEnd.ANSWERED)
            held: list[ToolCalled] = []
            ending: TurnEnd | None = None
            for made in reply.calls:
                tool = self.toolset.get(made.name)
                try:
                    called = ToolCalled(turn=turn, call_id=made.id, name=made.name,
                                        arguments=made.arguments,
                                        note=self.annotate(made.name, made.arguments, None))
                except Exception:  # noqa: BLE001 — as a tool that fails
                    log.exception("agent turn %s could not describe tool %s", turn, made.name)
                    return end(TurnEnd.FAILED, "MI0220",
                               "Something went wrong while the agent worked. Try again.")
                emit(called)
                # ***Ask first***: a change waits for the person; reads run at once.
                if self.ask_first and tool is not None and tool.writes:
                    held.append(called)
                    continue
                result = self._run_one(turn, ctx, called, emit)
                if result is None:
                    return end(TurnEnd.FAILED, "MI0220",
                               "Something went wrong while the agent worked. Try again.")
                if tool is None or not result.ok:
                    continue
                view = result.view.model_dump(mode="json") if result.view is not None else None
                if tool.card is not None:
                    emit(Card(turn=turn, card=tool.card, body=view or {}))
                if tool.outcome is Outcome.ASKS:
                    ending = TurnEnd.ASKED
                    break
                if tool.outcome is Outcome.ENDS_TURN:
                    ending = TurnEnd.ANSWERED
                    break
            # **A held change waits even when the reply also asked or ended** (final review): the
            # turn ends `waiting`, so no recorded call is left without a result.
            if held:
                emit(Card(turn=turn, card="permission", body={"calls": [
                    {"call_id": c.call_id, "name": c.name, "arguments": c.arguments,
                     "label": c.note.get("label", c.name),
                     "because": c.arguments.get("because")} for c in held]}))
                return end(TurnEnd.WAITING)
            if ending is not None:
                return end(ending)
            if spent > self.max_tokens:
                break
        return end(TurnEnd.LIMIT)
