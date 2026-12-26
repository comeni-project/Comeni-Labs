"""Comeni's own agent loop on the core: events out, outcomes read from tools, never names."""

from comeni_ai import ModelAccess
from comeni_ai.agent import AgentReply, ScriptedAgentTransport, ToolCall
from comeni_ai.agent.events import Card, Ended, Said, Text, ToolCalled, ToolReturned, TurnEnd, Used
from comeni_ai.agent.loop import ComeniLoop
from comeni_ai.agent.sink import MemorySink
from comeni_ai.agent.tools import Outcome, Tool, Toolset
from comeni_ai.client import ModelUnavailableError, Usage
from comeni_core.diagnostics import coded
from pydantic import BaseModel

ACCESS = ModelAccess(model="fake/test")


class Sum(BaseModel):
    a: int
    b: int


class Total(BaseModel):
    kind: str = "total"
    total: int


class Question(BaseModel):
    question: str


class Asked(BaseModel):
    kind: str = "asked"
    question: str


def _add(ctx, args: Sum) -> Total:
    return Total(total=args.a + args.b)


def _ask(ctx, args: Question) -> Asked:
    return Asked(question=args.question)


def _boom(ctx, args: Sum) -> Total:
    raise RuntimeError("a bug")


TOOLS = Toolset([
    Tool("add", "Add two numbers.", Sum, _add, done="Did add", doing="Doing add"),
    Tool("ask", "Ask the person.", Question, _ask, outcome=Outcome.ASKS, card="question",
         done="Did ask", doing="Doing ask"),
    Tool("reply", "Not special: continues like any tool.", Sum, _add,
         done="Did reply", doing="Doing reply"),
    Tool("boom", "Fails.", Sum, _boom, done="Did boom", doing="Doing boom"),
])
USAGE = Usage(model="fake/test", duration_ms=1, input_tokens=100, output_tokens=10)


class Stops:
    def __init__(self, after: int):
        self.calls, self.after = 0, after

    def stopped(self) -> bool:
        self.calls += 1
        return self.calls > self.after


class Never:
    def stopped(self) -> bool:
        return False


def _loop(replies, *, deltas=None, max_steps=8, max_tokens=10_000, wait=None, records=None):
    transport = ScriptedAgentTransport(replies, deltas=deltas)
    loop = ComeniLoop(transport, ACCESS, TOOLS, max_steps=max_steps, max_tokens=max_tokens,
                      record=(lambda sent, reply, failure: records.append(failure))
                      if records is not None else None, wait=wait or (lambda s: None))
    return loop, transport


def _run(loop, sink=None, controls=None):
    sink = sink or MemorySink()
    history = [Said(turn=0, text="2+2?")]
    end = loop.run_turn(1, "system", history, None, sink, controls or Never())
    return end, sink


def _kinds(sink):
    return [e.kind for e in sink.events]


def test_a_reply_without_tool_calls_ends_the_turn_answered():
    loop, _ = _loop([AgentReply(text="4", usage=USAGE)])
    end, sink = _run(loop)
    assert end is TurnEnd.ANSWERED
    assert _kinds(sink) == ["text", "usage", "turn_end"]
    assert sink.events[0] == Text(turn=1, text="4")
    assert sink.events[1] == Used(turn=1, input=100, output=10, cached=None, window=None)
    assert sink.events[2] == Ended(turn=1, reason=TurnEnd.ANSWERED)


def test_tool_calls_run_and_their_results_go_back():
    first = AgentReply(calls=[ToolCall(id="c1", name="add", arguments={"a": 1, "b": 2}),
                              ToolCall(id="c2", name="add", arguments={"a": 3, "b": 4})])
    loop, transport = _loop([first, AgentReply(text="3 and 7")])
    end, sink = _run(loop)
    assert end is TurnEnd.ANSWERED
    assert _kinds(sink) == ["tool_call", "tool_result", "tool_call", "tool_result", "text",
                            "turn_end"]
    assert sink.events[1] == ToolReturned(turn=1, call_id="c1", name="add", ok=True,
                                          view={"kind": "total", "total": 3})
    second = transport.sent[1]
    assert [m["role"] for m in second[-3:]] == ["assistant", "tool", "tool"]
    assert [m["tool_call_id"] for m in second[-2:]] == ["c1", "c2"]
    assert second[-2]["content"] == '{"tool":"add","ok":true,"view":{"kind":"total","total":3}}'


def test_a_tool_with_outcome_asks_ends_the_turn_asked_with_its_card():
    asking = AgentReply(calls=[ToolCall(id="c1", name="ask", arguments={"question": "Paired?"})])
    loop, _ = _loop([asking])
    end, sink = _run(loop)
    assert end is TurnEnd.ASKED
    assert sink.events[-2] == Card(turn=1, card="question",
                                   body={"kind": "asked", "question": "Paired?"})
    assert sink.events[-1] == Ended(turn=1, reason=TurnEnd.ASKED)


def test_the_loop_never_checks_a_tool_by_name():
    named = AgentReply(calls=[ToolCall(id="c1", name="reply", arguments={"a": 1, "b": 1})])
    loop, _ = _loop([named, AgentReply(text="done")])
    end, sink = _run(loop)
    assert end is TurnEnd.ANSWERED
    assert sink.events[-2] == Text(turn=1, text="done")


def test_text_streams_as_deltas_then_is_recorded_once():
    loop, _ = _loop([AgentReply(text="Hello")], deltas=[["Hel", "lo"]])
    _, sink = _run(loop)
    assert sink.deltas == [(1, "Hel"), (1, "lo")]
    assert [e for e in sink.events if e.kind == "text"] == [Text(turn=1, text="Hello")]


def test_a_stop_between_steps_ends_the_turn_stopped():
    first = AgentReply(calls=[ToolCall(id="c1", name="add", arguments={"a": 1, "b": 2})])
    loop, transport = _loop([first, AgentReply(text="never")])
    end, sink = _run(loop, controls=Stops(after=1))
    assert end is TurnEnd.STOPPED
    assert len(transport.sent) == 1
    assert sink.events[-1] == Ended(turn=1, reason=TurnEnd.STOPPED)


def test_the_step_limit_ends_the_turn_limit():
    again = AgentReply(calls=[ToolCall(id="c1", name="add", arguments={"a": 1, "b": 2})])
    loop, transport = _loop([again, again], max_steps=2)
    end, sink = _run(loop)
    assert end is TurnEnd.LIMIT
    assert len(transport.sent) == 2
    assert sink.events[-1] == Ended(turn=1, reason=TurnEnd.LIMIT)


def test_the_token_limit_ends_the_turn_limit():
    costly = AgentReply(calls=[ToolCall(id="c1", name="add", arguments={"a": 1, "b": 2})],
                        usage=USAGE)
    loop, transport = _loop([costly, costly], max_tokens=50)
    end, _ = _run(loop)
    assert end is TurnEnd.LIMIT
    assert len(transport.sent) == 1


class _Flaky:
    """Fails the way a passing provider failure does, then answers."""

    def __init__(self, failures: int, transient: bool = True):
        self.failures, self.transient, self.sent = failures, transient, []

    def converse(self, access, messages, tools, *, tool_choice=None, cache_key=None,
                 on_delta=None):
        self.sent.append(messages)
        if len(self.sent) <= self.failures:
            failure = ModelUnavailableError(coded("MA0007", "fake/test: overloaded"))
            failure.transient = self.transient
            raise failure
        return AgentReply(text="ok")


def test_a_transient_failure_is_tried_again_and_each_try_recorded():
    records, waits = [], []
    loop = ComeniLoop(_Flaky(2), ACCESS, TOOLS, max_steps=4, max_tokens=1000,
                      record=lambda sent, reply, failure: records.append(failure),
                      wait=waits.append)
    end, _ = _run(loop)
    assert end is TurnEnd.ANSWERED
    assert records == ["MA0007", "MA0007", None]
    assert waits == [1.0, 2.0]


def test_a_provider_failure_ends_the_turn_failed_with_its_code():
    loop = ComeniLoop(_Flaky(9, transient=False), ACCESS, TOOLS, max_steps=4, max_tokens=1000,
                      wait=lambda s: None)
    end, sink = _run(loop)
    assert end is TurnEnd.FAILED
    assert sink.events[-1].reason is TurnEnd.FAILED
    assert sink.events[-1].code == "MA0007"


def test_a_tool_that_raises_ends_the_turn_failed_MI0220():
    broken = AgentReply(calls=[ToolCall(id="c1", name="boom", arguments={"a": 1, "b": 2})])
    loop, _ = _loop([broken])
    end, sink = _run(loop)
    assert end is TurnEnd.FAILED
    assert sink.events[-1].code == "MI0220"
    assert sink.events[-2] == ToolReturned(turn=1, call_id="c1", name="boom", ok=False,
                                           refusal="MI0220")


def test_an_unknown_tool_and_bad_arguments_go_back_as_refusals():
    wrong = AgentReply(calls=[ToolCall(id="c1", name="nope<>", arguments={}),
                              ToolCall(id="c2", name="add", arguments={"a": "x"})])
    loop, _ = _loop([wrong, AgentReply(text="sorry")])
    _, sink = _run(loop)
    results = [e for e in sink.events if isinstance(e, ToolReturned)]
    assert results[0].ok is False and results[0].name == "nope??"
    assert results[0].refusal == "there is no tool called nope??"
    assert results[1].ok is False and results[1].refusal.startswith("MI0204: ")


def test_annotate_adds_the_callers_notes_to_tool_events():
    first = AgentReply(calls=[ToolCall(id="c1", name="add", arguments={"a": 1, "b": 2})])
    transport = ScriptedAgentTransport([first, AgentReply(text="3")])
    loop = ComeniLoop(transport, ACCESS, TOOLS, max_steps=4, max_tokens=1000,
                      annotate=lambda name, arguments, result: {
                          "label": f"{name} {result is None}"})
    _, sink = _run(loop)
    called = next(e for e in sink.events if isinstance(e, ToolCalled))
    returned = next(e for e in sink.events if isinstance(e, ToolReturned))
    assert called.note == {"label": "add True"}
    assert returned.note == {"label": "add False"}


def test_a_stop_while_streaming_keeps_the_text_so_far():
    stop_at = 1
    loop, _ = _loop([AgentReply(text="Hello there")], deltas=[["Hello", " there"]])
    sink = MemorySink()

    class StopsOnSecondChunk:
        def __init__(self):
            self.seen = 0

        def stopped(self):
            return len(sink.deltas) > stop_at

    end = loop.run_turn(1, "system", [Said(turn=0, text="hi")], None, sink, StopsOnSecondChunk())
    assert end is TurnEnd.STOPPED
    assert [e for e in sink.events if e.kind == "text"] == [Text(turn=1, text="Hello there")]


def test_a_note_that_raises_fails_the_turn_rather_than_leaving_it_pending():
    first = AgentReply(calls=[ToolCall(id="c1", name="add", arguments={"a": 1, "b": 2})])
    transport = ScriptedAgentTransport([first])

    def annotate(name, arguments, result):
        if result is not None:
            raise RuntimeError("bad blueprint")
        return {}

    loop = ComeniLoop(transport, ACCESS, TOOLS, max_steps=4, max_tokens=1000, annotate=annotate)
    end, sink = _run(loop)
    assert end is TurnEnd.FAILED
    assert sink.events[-1].code == "MI0220"
    assert sink.events[-2] == ToolReturned(turn=1, call_id="c1", name="add", ok=False,
                                           refusal="MI0220")


WRITES = Toolset([
    Tool("add", "Add two numbers.", Sum, _add, done="Did add", doing="Doing add"),
    Tool("write", "Change something.", Sum, _add, writes=True,
         done="Did write", doing="Doing write"),
    Tool("ask", "Ask the person.", Question, _ask, outcome=Outcome.ASKS, card="question",
         done="Did ask", doing="Doing ask"),
])


def test_a_held_change_with_a_question_still_waits_with_every_call_answered_or_held():
    """Final review, issue 2: a reply that holds a write and then asks ended `asked`, and the held
    call never got a result, so every later turn sent a tool call with no answer."""
    both = AgentReply(calls=[ToolCall(id="w", name="write", arguments={"a": 2, "b": 2}),
                             ToolCall(id="q", name="ask", arguments={"question": "Paired?"})])
    loop = ComeniLoop(ScriptedAgentTransport([both]), ACCESS, WRITES, max_steps=4,
                      max_tokens=1000, ask_first=True)
    end, sink = _run(loop)
    assert end is TurnEnd.WAITING
    card = [e for e in sink.events if isinstance(e, Card) and e.card == "permission"]
    assert [c["call_id"] for c in card[0].body["calls"]] == ["w"]


def test_ask_first_holds_the_writes_of_a_reply_and_runs_its_reads():
    mixed = AgentReply(calls=[ToolCall(id="r", name="add", arguments={"a": 1, "b": 1}),
                              ToolCall(id="w1", name="write", arguments={"a": 2, "b": 2}),
                              ToolCall(id="w2", name="write", arguments={"a": 3, "b": 3})])
    transport = ScriptedAgentTransport([mixed])
    loop = ComeniLoop(transport, ACCESS, WRITES, max_steps=4, max_tokens=1000, ask_first=True)
    end, sink = _run(loop)
    assert end is TurnEnd.WAITING
    results = [e for e in sink.events if isinstance(e, ToolReturned)]
    assert [r.call_id for r in results] == ["r"], "the read ran; the writes wait"
    card = next(e for e in sink.events if isinstance(e, Card))
    assert card.card == "permission"
    assert [c["call_id"] for c in card.body["calls"]] == ["w1", "w2"]
    assert len(transport.sent) == 1


def test_allowing_runs_the_held_writes_and_goes_on():
    held = [Said(turn=0, text="go"),
            ToolCalled(turn=1, call_id="w1", name="write", arguments={"a": 2, "b": 2}),
            Card(turn=1, card="permission", body={"calls": [{"call_id": "w1"}]}),
            Ended(turn=1, reason=TurnEnd.WAITING)]
    transport = ScriptedAgentTransport([AgentReply(text="done")])
    loop = ComeniLoop(transport, ACCESS, WRITES, max_steps=4, max_tokens=1000, ask_first=True)
    sink = MemorySink()
    end = loop.run_turn(1, "system", held, None, sink, Never(), resume=True)
    assert end is TurnEnd.ANSWERED
    assert sink.events[0] == ToolReturned(turn=1, call_id="w1", name="write", ok=True,
                                          view={"kind": "total", "total": 4})
    assert transport.sent[0][-2]["tool_calls"][0]["id"] == "w1"
    assert transport.sent[0][-1]["tool_call_id"] == "w1"


def test_denying_tells_the_model_the_person_declined():
    held = [Said(turn=0, text="go"),
            ToolCalled(turn=1, call_id="w1", name="write", arguments={"a": 2, "b": 2}),
            Ended(turn=1, reason=TurnEnd.WAITING)]
    transport = ScriptedAgentTransport([AgentReply(text="I will not change it.")])
    loop = ComeniLoop(transport, ACCESS, WRITES, max_steps=4, max_tokens=1000, ask_first=True)
    sink = MemorySink()
    loop.run_turn(1, "system", held, None, sink, Never(), resume=False)
    assert sink.events[0] == ToolReturned(turn=1, call_id="w1", name="write", ok=False,
                                          refusal="the person declined this change")
    assert "declined" in transport.sent[0][-1]["content"]


def test_review_after_runs_writes_at_once():
    writes = AgentReply(calls=[ToolCall(id="w", name="write", arguments={"a": 1, "b": 1})])
    loop = ComeniLoop(ScriptedAgentTransport([writes, AgentReply(text="ok")]), ACCESS, WRITES,
                      max_steps=4, max_tokens=1000)
    end, sink = _run(loop)
    assert end is TurnEnd.ANSWERED and not any(isinstance(e, Card) for e in sink.events)
