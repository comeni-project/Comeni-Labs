"""What the model is sent, built from the event record and nothing else.

The loop rebuilds its messages from the events at every step, so a live turn and a replay of the
same record send the same messages by construction. Three rules shape the history:

- **Tool calls and results stay**, in the provider's shape: one assistant message per round with
  its calls (and any text written just before them), then one tool message per result.
- **Old results are stubs.** A result from an agent turn older than the last `keep_whole` keeps
  its tool and whether it worked, not its view: the model can call the tool again.
- **A compaction stands in for what it covers.** The latest summary replaces every event of turns
  `first`..`last`.
"""

import json
from collections.abc import Callable, Sequence

from comeni_ai.agent.events import (
    Compacted,
    Ended,
    Event,
    Said,
    Text,
    ToolCalled,
    ToolReturned,
    TurnEnd,
    Used,
)

SUMMARY = "Summary of the conversation so far:\n"


def _person(said: Said) -> str:
    if not said.mentions:
        return said.text
    return f"{said.text}\n\n(Pointed at: {', '.join(said.mentions)})"


def result_content(result: ToolReturned, *, whole: bool = True) -> str:
    """A result as the model reads it: compact JSON, the view kept in its recorded key order."""
    body: dict = {"tool": result.name, "ok": result.ok}
    if whole and result.view is not None:
        body["view"] = result.view
    if whole and result.refusal is not None:
        body["refusal"] = result.refusal
    return json.dumps(body, separators=(",", ":"))


def messages(system: str, events: Sequence[Event], *, keep_whole: int = 3,
             person: Callable[[Said], str] = _person) -> list[dict]:
    compaction = next((e for e in reversed(events) if isinstance(e, Compacted)), None)
    kept = [e for e in events if not isinstance(e, Compacted)
            and not (compaction and compaction.first <= e.turn <= compaction.last)]
    agent_turns = sorted({e.turn for e in kept if not isinstance(e, Said)})
    whole_from = agent_turns[-keep_whole] if len(agent_turns) >= keep_whole else -1

    out: list[dict] = [{"role": "system", "content": system}]
    if compaction is not None:
        out.append({"role": "user", "content": SUMMARY + compaction.summary})
    pending: str | None = None
    round_: dict | None = None
    results: list[dict] = []

    def flush_text() -> None:
        nonlocal pending
        if pending is not None:
            out.append({"role": "assistant", "content": pending})
            pending = None

    def close_round() -> None:
        nonlocal round_, results
        if round_ is not None:
            out.append(round_)
            out.extend(results)
        round_, results = None, []

    for event in kept:
        if isinstance(event, ToolCalled):
            if round_ is None:
                round_ = {"role": "assistant", "content": pending, "tool_calls": []}
                pending = None
            round_["tool_calls"].append({"id": event.call_id, "type": "function", "function": {
                "name": event.name, "arguments": json.dumps(event.arguments, sort_keys=True)}})
        elif isinstance(event, ToolReturned):
            results.append({"role": "tool", "tool_call_id": event.call_id,
                            "content": result_content(event, whole=event.turn >= whole_from)})
        elif isinstance(event, Text):
            close_round()
            flush_text()
            pending = event.text
        elif isinstance(event, Said):
            close_round()
            flush_text()
            out.append({"role": "user", "content": person(event)})
        elif isinstance(event, Used) or (isinstance(event, Ended)
                                          and event.reason is not TurnEnd.WAITING):
            # A turn that waits on the person is not over: its held calls' results follow.
            close_round()
    close_round()
    flush_text()
    return out
