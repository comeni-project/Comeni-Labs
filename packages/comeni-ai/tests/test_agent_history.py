"""What the model is sent, built from the event record alone."""

import json

from comeni_ai.agent.events import Compacted, Ended, Said, Text, ToolCalled, ToolReturned, TurnEnd
from comeni_ai.agent.history import messages


def _turn(n: int, said: str, *, tool: bool = True, answer: str = "ok"):
    """A person turn `n` and the agent's turn `n + 1`, with one tool round."""
    events = [Said(turn=n, text=said)]
    if tool:
        events += [ToolCalled(turn=n + 1, call_id=f"c{n}", name="read",
                              arguments={"b": 2, "a": 1}),
                   ToolReturned(turn=n + 1, call_id=f"c{n}", name="read", ok=True,
                                view={"kind": "text", "text": f"view {n}"})]
    events += [Text(turn=n + 1, text=answer), Ended(turn=n + 1, reason=TurnEnd.ANSWERED)]
    return events


def test_history_keeps_tool_calls_and_results_in_provider_shape():
    sent = messages("sys", _turn(0, "hello"))
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "tool", "assistant"]
    call = sent[2]["tool_calls"][0]
    assert call["id"] == "c0" and call["function"]["name"] == "read"
    assert call["function"]["arguments"] == '{"a": 1, "b": 2}'
    result = '{"tool":"read","ok":true,"view":{"kind":"text","text":"view 0"}}'
    assert sent[3] == {"role": "tool", "tool_call_id": "c0", "content": result}
    assert sent[4] == {"role": "assistant", "content": "ok"}


def test_text_said_before_a_tool_round_rides_on_its_assistant_message():
    events = [Said(turn=0, text="go"), Text(turn=1, text="Reading first."),
              ToolCalled(turn=1, call_id="c", name="read", arguments={}),
              ToolReturned(turn=1, call_id="c", name="read", ok=True, view=None),
              Text(turn=1, text="Done.")]
    sent = messages("sys", events)
    assert sent[2]["content"] == "Reading first." and sent[2]["tool_calls"]
    assert sent[-1] == {"role": "assistant", "content": "Done."}


def test_old_tool_results_become_stubs_after_three_turns():
    events = [e for n in range(0, 10, 2) for e in _turn(n, f"q{n}")]  # agent turns 1,3,5,7,9
    sent = messages("sys", events, keep_whole=3)
    tools = [m for m in sent if m["role"] == "tool"]
    assert [json.loads(m["content"]) for m in tools[:2]] == [
        {"tool": "read", "ok": True}, {"tool": "read", "ok": True}]
    assert all("view" in json.loads(m["content"]) for m in tools[2:])


def test_a_compaction_replaces_the_turns_it_covers():
    events = [*_turn(0, "first"), *_turn(2, "second"),
              Compacted(turn=4, summary="They asked twice.", first=0, last=3, before=900,
                        after=40),
              *_turn(4, "third")]
    sent = messages("sys", events)
    contents = [m.get("content") for m in sent]
    assert "first" not in contents and "second" not in contents
    assert sent[1] == {"role": "user",
                       "content": "Summary of the conversation so far:\nThey asked twice."}
    assert sent[2]["content"] == "third"


def test_history_is_the_same_for_the_same_events():
    events = [e for n in range(0, 6, 2) for e in _turn(n, f"q{n}")]
    assert messages("sys", events) == messages("sys", list(events))


def test_a_persons_words_can_be_rendered_by_the_caller():
    events = [Said(turn=0, text="look", extra={"console": "last lines"})]
    sent = messages("sys", events, person=lambda s: f"{s.text} [{s.extra['console']}]")
    assert sent[1] == {"role": "user", "content": "look [last lines]"}
