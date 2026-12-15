"""Old conversations open after the move to events: each turn's blocks become events, once."""

from comeni_ai.agent.events import Event
from mendel_api.migration_data.agent_events_v1 import events_of_turn
from pydantic import TypeAdapter

EVENT = TypeAdapter(Event)


def test_an_assistant_turns_blocks_become_events_in_order():
    blocks = [
        {"id": "say-3-0", "kind": "message", "text": "Reading first.", "narration": True},
        {"id": "tool-3-1", "kind": "tool", "name": "read_pipeline", "ok": True,
         "label": "Read the pipeline"},
        {"id": "tool-3-2", "kind": "tool", "name": "set_value", "ok": False,
         "label": "Set threads to 8", "summary": "MI0201: the pipeline changed", "node": "s1"},
        {"id": "ask-3", "kind": "ask", "question_id": "q1", "question": "Paired?",
         "shape": "yes_no", "options": [], "unit": "", "type_id": None},
        {"id": "command-3-4", "kind": "command", "command": "ls", "read_only": True,
         "because": "to see the files"},
        {"id": "limit-3", "kind": "notice", "notice": "limit", "text": "I stopped here."},
    ]
    events = events_of_turn(role="assistant", seq=3, text="", blocks=blocks)
    assert [e["kind"] for e in events] == [
        "text", "tool_call", "tool_result", "tool_call", "tool_result", "card", "card",
        "turn_end"]
    assert all(e["turn"] == 3 for e in events)
    for event in events:
        EVENT.validate_python(event)
    assert events[1] == {"kind": "tool_call", "turn": 3, "call_id": "tool-3-1",
                         "name": "read_pipeline", "arguments": {},
                         "note": {"label": "Read the pipeline"}}
    assert events[4]["ok"] is False
    assert events[4]["refusal"] == "MI0201: the pipeline changed"
    assert events[4]["note"] == {"label": "Set threads to 8", "node": "s1"}
    assert events[5] == {"kind": "card", "turn": 3, "card": "question", "body": {
        "kind": "asked", "id": "q1", "question": "Paired?", "shape": "yes_no", "options": [],
        "unit": "", "type_id": None}}
    assert events[6]["body"] == {"kind": "command", "command": "ls", "read_only": True,
                                 "because": "to see the files"}
    assert events[7] == {"kind": "turn_end", "turn": 3, "reason": "limit", "code": None,
                         "text": "I stopped here."}


def test_a_person_turn_becomes_said_with_what_the_console_showed():
    blocks = [{"id": "console-2", "kind": "console", "run": "r1", "console": "ERROR x",
               "shell": "$ ls"}]
    [said] = events_of_turn(role="person", seq=2, text="why did it fail?", blocks=blocks)
    assert said == {"kind": "said", "turn": 2, "text": "why did it fail?", "mentions": [],
                    "extra": {"console": {"run": "r1", "console": "ERROR x", "shell": "$ ls"}}}
    EVENT.validate_python(said)


def test_a_refusal_notice_ends_the_turn_failed_with_its_code():
    blocks = [{"id": "failed-5", "kind": "notice", "notice": "refusal", "text": "No answer.",
               "code": "MA0007"}]
    [ended] = events_of_turn(role="assistant", seq=5, text="", blocks=blocks)
    assert ended == {"kind": "turn_end", "turn": 5, "reason": "failed", "code": "MA0007",
                     "text": "No answer."}


def test_an_empty_pending_turn_becomes_nothing():
    assert events_of_turn(role="assistant", seq=7, text="", blocks=[]) == []


def test_a_running_tool_line_left_by_a_crash_is_a_failed_result():
    blocks = [{"id": "tool-9-0", "kind": "tool", "name": "resolve", "ok": True,
               "running": True, "label": "Building the pipeline"}]
    events = events_of_turn(role="assistant", seq=9, text="", blocks=blocks)
    assert events[1]["ok"] is False
