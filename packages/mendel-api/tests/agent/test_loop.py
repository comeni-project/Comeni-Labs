"""The builder agent's loop (#463): tool calls, a reply, refusals back to the model, limits,
failures, and a question that ends the turn. A scripted transport stands in for the model."""

import pytest
from comeni_ai.agent import AgentReply, ScriptedAgentTransport, ToolCall
from comeni_ai.client import ModelUnavailableError
from comeni_core.diagnostics import coded
from comeni_core.plan.draft import DraftGraph
from mendel_api.agent import builder, conversation, loop
from mendel_api.db import session_scope
from mendel_api.models import AgentTurn, AiInvocation
from mendel_api.services import agent_record as record
from mendel_api.services import drafts
from mendel_api.settings import settings
from mendel_api_tests.blocks import blocks_of
from mendel_api_tests.building import clean as clean
from mendel_api_tests.database import reachable
from sqlalchemy import select

pytestmark = pytest.mark.skipif(not reachable(), reason="no database")


def _call(name, **arguments) -> AgentReply:
    return AgentReply(calls=[ToolCall(id=f"c-{name}", name=name, arguments=arguments)])


def _say(text) -> AgentReply:
    """The answer: plain text, no tool calls (prompt v8)."""
    return AgentReply(text=text)


def _blocks(session_id, seq) -> list[dict]:
    """The turn as the old screen's blocks, projected from its events."""
    return blocks_of([e for e in record.events(loop.conversation_of(session_id))
                      if e["turn"] == seq])


def _turn(session_id, seq) -> AgentTurn:
    with session_scope() as db:
        return db.scalar(select(AgentTurn).where(
            AgentTurn.conversation_id == loop.conversation_of(session_id), AgentTurn.seq == seq))


def _started(monkeypatch, replies, text="gene counts from my RNA-seq reads"):
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    script = ScriptedAgentTransport(replies)
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    seq = loop.add_person_turn(session_id, text)
    loop.run_turn(session_id, seq, transport=script)
    return session_id, seq, script


def test_a_turn_calls_tools_then_replies(clean, monkeypatch):
    session_id, seq, _ = _started(monkeypatch, [_call("read_goal"), _say("Here is what I built")])
    turn = _turn(session_id, seq)
    assert turn.state == "answered"
    blocks = _blocks(session_id, seq)
    assert [(b["kind"], b.get("name"), b.get("ok")) for b in blocks] == [
        ("tool", "read_goal", True), ("message", None, None)]
    assert blocks[-1]["text"] == "Here is what I built"
    with session_scope() as db:
        calls = db.scalars(select(AiInvocation).where(
            AiInvocation.conversation_id == loop.conversation_of(session_id))).all()
    assert [(c.agent, c.purpose, c.state) for c in calls] == [("builder", "agent", "succeeded")] * 2


def test_the_agent_narrates_and_the_running_tool_shows_while_it_runs(clean, monkeypatch):
    """#504: what the agent says beside a tool call is narration, drawn with the trail; the tool
    it is running is written before it returns, so the page can say what is happening."""
    from comeni_ai.agent import loop as core

    seen: list[list[dict]] = []
    real = core.call

    def watching(toolset, ctx, name, arguments):
        with session_scope() as db:
            turn = db.scalars(select(AgentTurn).where(
                AgentTurn.conversation_id == loop.conversation_of(ctx.session_id))
                .order_by(AgentTurn.seq.desc())).first()
            if name == "read_goal":
                seen.append(_blocks(ctx.session_id, turn.seq))
        return real(toolset, ctx, name, arguments)

    monkeypatch.setattr(core, "call", watching)
    session_id, seq, _ = _started(monkeypatch, [
        AgentReply(text="Let me see what you asked for.",
                   calls=[ToolCall(id="c-read_goal", name="read_goal", arguments={})]),
        _say("Nothing is built yet.")])
    [during] = seen
    assert during[-1]["kind"] == "tool" and during[-1]["running"] is True
    assert during[-1]["label"] == "Reading the goal"
    assert (during[0]["kind"], during[0]["narration"]) == ("message", True)
    blocks = _blocks(session_id, seq)
    assert [(b["kind"], b.get("narration"), b.get("running")) for b in blocks] == [
        ("message", True, None), ("tool", None, None), ("message", False, None)]
    assert blocks[1]["label"] == "Read the goal"


def test_a_tool_that_crashes_fails_the_turn_and_nothing_stays_running(clean, monkeypatch):
    """#463 review: an error that is no engine refusal must not leave the turn pending forever,
    with its tool line still saying it is running and the page polling for an answer."""
    from comeni_ai.agent import loop as core

    def broken(toolset, ctx, name, arguments):
        raise RuntimeError("the database went away")

    monkeypatch.setattr(core, "call", broken)
    session_id, seq, _ = _started(monkeypatch, [_call("read_goal"), _say("never")])
    turn, blocks = _turn(session_id, seq), _blocks(session_id, seq)
    assert turn.state == "failed"
    assert not any(b.get("running") for b in blocks), "nothing says it is still running"
    [notice] = [b for b in blocks if b["kind"] == "notice"]
    assert notice["code"] == "MI0220" and "database" not in notice["text"]


def test_a_tool_name_the_engine_cannot_print_is_a_refusal(clean):
    from mendel_api.agent.tools import ToolContext
    from mendel_api_tests.agent_tools import call

    result = call(ToolContext(draft_id="d", session_id=None, who="ana", expected_revision=0),
                  "read_goal\n" + "x" * 300, {})
    assert result.ok is False and "no tool" in result.refusal


def test_a_tool_line_names_the_step_it_touched(clean, monkeypatch):
    """#499: the pipeline file links an answer to the steps the agent read or changed, from the
    tools it called — a link the engine derives, never one the model writes."""
    from mendel_api.services import decisions
    from mendel_resolver.goal import Goal
    from support.example import example_mapping

    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    with session_scope() as db:
        from mendel_api.models import PipelineAuthoringSession
        draft = db.get(PipelineAuthoringSession, session_id).draft_id
    decisions.import_goal(draft, Goal.model_validate(example_mapping()), who="ana")
    seq = loop.add_person_turn(session_id, "build it, then look at the aligner")
    from comeni_ai.agent import ScriptedAgentTransport
    loop.run_turn(session_id, seq, transport=ScriptedAgentTransport([
        _call("resolve"), _call("read_step", node="star_align"), _call("read_goal"),
        _say("Read it.")]))
    tools = [b for b in _blocks(session_id, seq) if b["kind"] == "tool"]
    assert [(t["name"], t.get("node")) for t in tools] == [
        ("resolve", None), ("read_step", "star_align"), ("read_goal", None)]


def test_a_step_link_is_only_a_step_the_pipeline_has(clean, monkeypatch):
    """Plan 2 review I6: a refused call, or a node the pipeline does not have, links nothing; and
    a lookup that fails ends the turn failed, never stuck working."""
    session_id, seq, _ = _started(monkeypatch, [
        _call("read_step", node="star_alignn"), _say("Read it.")])
    [line] = [b for b in _blocks(session_id, seq) if b["kind"] == "tool"]
    assert line.get("node") is None

    def broken(*args):
        raise RuntimeError("bad blueprint")

    monkeypatch.setattr(builder, "node_of", broken)
    session_id, seq, _ = _started(monkeypatch, [_call("read_goal"), _say("never")])
    turn = _turn(session_id, seq)
    assert turn.state == "failed" and not any(b.get("running")
                                              for b in _blocks(session_id, seq))


def test_a_tool_free_reply_is_the_answer_and_ends_the_turn(clean, monkeypatch):
    """Builder protocol v4 (operator override, 2026-11-17): a reply without tools is the
    answer. No reminder is inserted and no second call is made, whatever its wording."""
    text = ("I'm checking the uploaded yeast samples and the current analysis before choosing "
            "a gene-counting workflow.")
    session_id, seq, script = _started(monkeypatch, [AgentReply(text=text)])
    turn = _turn(session_id, seq)
    assert turn.state == "answered" and len(script.sent) == 1
    assert [(b["kind"], b["text"], b["narration"]) for b in _blocks(session_id, seq)] == [
        ("message", text, False)]
    assert script.tool_choices == [None], "required tool choice is not sent"


def test_a_tool_refusal_goes_back_to_the_model(clean, monkeypatch):
    session_id, seq, script = _started(
        monkeypatch, [_call("want", type_id="no.such.type", because="test"), _say("Sorry")])
    sent_back = [m for m in script.sent[1] if m["role"] == "tool"]
    assert sent_back and "MI0204" in sent_back[-1]["content"]
    assert _turn(session_id, seq).state == "answered"


def test_the_turn_stops_at_the_step_limit(clean, monkeypatch):
    monkeypatch.setattr(settings, "agent_max_steps", 3)
    session_id, seq, _ = _started(monkeypatch, [_call("read_goal")] * 4)
    turn, blocks = _turn(session_id, seq), _blocks(session_id, seq)
    assert turn.state == "answered"
    assert blocks[-1]["kind"] == "notice" and blocks[-1]["notice"] == "limit"
    again = loop.add_person_turn(session_id, "go on")
    loop.run_turn(session_id, again, transport=ScriptedAgentTransport([_say("Going on")]))
    assert _turn(session_id, again).state == "answered"


def test_a_provider_failure_fails_the_turn_with_its_code(clean, monkeypatch):
    class Down:
        def converse(self, access, messages, tools, *, tool_choice=None, cache_key=None,
                     on_delta=None):
            raise ModelUnavailableError(coded("MA0007", "fake/test: unreachable"))

    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    seq = loop.add_person_turn(session_id, "hello")
    loop.run_turn(session_id, seq, transport=Down())
    turn, blocks = _turn(session_id, seq), _blocks(session_id, seq)
    assert turn.state == "failed"
    assert blocks[-1]["notice"] == "refusal" and blocks[-1]["code"] == "MA0007"


def test_a_reached_usage_limit_says_so_rather_than_did_not_answer(clean, monkeypatch):
    """Walk 2026-11-16: the person read "The AI did not answer. Try again." for a limit that
    lasts hours."""
    class Limited:
        def converse(self, access, messages, tools, *, tool_choice=None, cache_key=None,
                     on_delta=None):
            raise ModelUnavailableError(coded(
                "MA0010", "the model's usage limit is reached; it resets at 22:28 UTC"))

    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    seq = loop.add_person_turn(session_id, "hello")
    loop.run_turn(session_id, seq, transport=Limited())
    notice = _blocks(session_id, seq)[-1]
    assert notice["code"] == "MA0010"
    assert notice["text"] == (
        "The model's usage limit is reached; it resets at 22:28 UTC. Try again then.")


def test_asking_ends_the_turn_with_the_question(clean, monkeypatch):
    session_id, seq, script = _started(
        monkeypatch, [_call("ask", question="Do you have a GTF?", shape="yes_no")])
    turn, blocks = _turn(session_id, seq), _blocks(session_id, seq)
    assert turn.state == "answered"
    assert blocks[-1]["kind"] == "ask"
    assert blocks[-1]["question"] == "Do you have a GTF?"
    assert len(script.sent) == 1, "the agent waits for the person after asking"


def test_no_model_configured_says_so_and_calls_nothing(clean, monkeypatch):
    monkeypatch.setattr(conversation, "model_access", lambda _kind: None)
    script = ScriptedAgentTransport([_say("never sent")])
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    seq = loop.add_person_turn(session_id, "gene counts")
    assert loop.run_turn(session_id, seq, transport=script) == "failed"
    [notice] = _blocks(session_id, seq)
    assert (notice["notice"], notice["code"]) == ("refusal", "MI0106")
    assert "Settings" in notice["text"]
    assert script.sent == [], "nothing reaches a provider without a model"


def test_the_conversation_crosses_as_the_declared_payload(clean, monkeypatch):
    """The person's words and the agent's own reach the model as `AgentRequest`'s turns."""
    from comeni_core.egress.agent import AgentRequest, Speaker

    session_id, seq, script = _started(monkeypatch, [_say("Gene counts, then.")])
    later = loop.add_person_turn(session_id, "and trim the reads first")
    loop.run_turn(session_id, later, transport=ScriptedAgentTransport([_say("Done.")]))
    sent = loop.conversation(session_id, later + 1)
    assert isinstance(sent, AgentRequest)
    assert [(t.speaker, t.content) for t in sent.turns] == [
        (Speaker.PERSON, "gene counts from my RNA-seq reads"),
        (Speaker.AGENT, "Gene counts, then."),
        (Speaker.PERSON, "and trim the reads first"), (Speaker.AGENT, "Done.")]


def test_each_model_call_records_protocol_v4_and_its_tool_definitions(clean, monkeypatch):
    session_id, seq, _ = _started(monkeypatch, [_call("read_goal"), _say("Here it is.")])
    with session_scope() as db:
        import json
        recorded = db.scalars(select(AiInvocation).where(
            AiInvocation.conversation_id == loop.conversation_of(session_id))
            .order_by(AiInvocation.started_at)).all()
    assert len(recorded) == 2
    assert all(i.prompt_id == "builder.agent.v8" and i.prompt_version == "v8" for i in recorded)
    assert all({"tool_specs", "tool_choice"} <= set(i.input_digests) for i in recorded)
    assert [json.loads(i.response)["tool_choice"] for i in recorded] == [None, None]


def test_tool_rounds_still_stop_at_the_token_limit(clean, monkeypatch):
    from comeni_ai.client import Usage

    monkeypatch.setattr(settings, "agent_max_tokens", 10)
    usage = Usage(model="fake/test", duration_ms=1, input_tokens=11, output_tokens=1)
    reply = _call("read_goal").model_copy(update={"usage": usage})
    session_id, seq, script = _started(monkeypatch, [reply])
    assert len(script.sent) == 1
    assert _blocks(session_id, seq)[-1]["notice"] == "limit"


def test_a_sessions_turns_run_one_at_a_time(clean, monkeypatch):
    """#505: each message queues a turn, and with two AI jobs a worker took the second while
    the first was still writing to the draft. A turn now waits for the one before it."""
    import threading

    import sqlalchemy as sa
    from mendel_api.db import engine

    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    seq = loop.add_person_turn(session_id, "gene counts")
    done = threading.Event()
    with engine.connect() as first:  # the turn before, still running
        first.execute(sa.text("SELECT pg_advisory_lock(:k)"), {"k": loop.turn_key(session_id)})
        worker = threading.Thread(target=lambda: (
            loop.run_turn(session_id, seq, transport=ScriptedAgentTransport([_say("done")])),
            done.set()))
        worker.start()
        assert not done.wait(1.0), "the turn ran while the one before held the session"
        first.execute(sa.text("SELECT pg_advisory_unlock(:k)"), {"k": loop.turn_key(session_id)})
    worker.join(10)
    assert done.is_set() and _turn(session_id, seq).state == "answered"


def test_every_call_of_a_session_names_the_same_conversation(clean, monkeypatch):
    """#555. Each round and each turn of one session sends the provider the same cache key, so
    its prompt cache finds the prefix of the last round; another session sends another. The
    key is a digest: the session id itself does not leave."""
    session_id, seq, script = _started(monkeypatch, [_call("read_goal"), _say("Built")])
    again = loop.add_person_turn(session_id, "and now?")
    later = ScriptedAgentTransport([_say("Done")])
    loop.run_turn(session_id, again, transport=later)
    keys = script.keys + later.keys
    assert len(keys) == 3 and len(set(keys)) == 1 and keys[0], keys
    assert session_id not in keys[0]
    other, _, elsewhere = _started(monkeypatch, [_say("Hi")])
    assert elsewhere.keys[0] != keys[0]


def test_a_tool_call_that_names_no_step_reads_no_blueprint(clean, monkeypatch):
    """#552. After every tool call the loop loaded the session's whole stored blueprint (about
    20 KB of JSON) to find the step it touched, even when the call named no step, tool or
    setting, where the answer is always none. Such a call reads nothing."""
    from mendel_api.db import engine
    from sqlalchemy import event

    session_id, _, _ = _started(monkeypatch, [_say("ok")])
    sent = []

    def heard(*args):
        sent.append(1)

    event.listen(engine, "before_cursor_execute", heard)
    try:
        assert builder.node_of(session_id, {}) is None
        assert builder.node_of(session_id, {"type_id": "fastq.reads"}) is None
    finally:
        event.remove(engine, "before_cursor_execute", heard)
    assert sent == []



def test_a_passing_provider_failure_is_tried_again_and_each_try_recorded(clean, monkeypatch):
    """#557. A 5xx or an overloaded provider failed the turn wherever it was, and trying the
    turn again re-spent every earlier round's tokens. The call is tried again, a bounded number
    of times with a growing wait, and every try is its own `ai_invocation` row."""
    waits = []
    monkeypatch.setattr(conversation, "_wait", waits.append)
    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())

    class Flaky:
        def __init__(self):
            self.calls = 0

        def converse(self, access, messages, tools, *, tool_choice=None, cache_key=None,
                     on_delta=None):
            self.calls += 1
            if self.calls < 3:
                failure = ModelUnavailableError(coded("MA0007", "529 overloaded_error"))
                failure.transient = True
                raise failure
            return _say("Built it")

    flaky = Flaky()
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    seq = loop.add_person_turn(session_id, "gene counts")
    loop.run_turn(session_id, seq, transport=flaky)
    assert _turn(session_id, seq).state == "answered"
    assert flaky.calls == 3 and len(waits) == 2 and waits[1] > waits[0]
    with session_scope() as db:
        rows = db.scalars(select(AiInvocation).where(
            AiInvocation.conversation_id == loop.conversation_of(session_id))).all()
    assert sorted(r.failure_code or "" for r in rows) == ["", "MA0007", "MA0007"]


def test_a_reached_usage_limit_is_not_tried_again(clean, monkeypatch):
    waits = []
    monkeypatch.setattr(conversation, "_wait", waits.append)

    class Limited:
        def converse(self, access, messages, tools, *, tool_choice=None, cache_key=None,
                     on_delta=None):
            raise ModelUnavailableError(coded("MA0010", "the model's usage limit is reached"))

    monkeypatch.setattr(conversation, "model_access", lambda _kind: object())
    session_id = loop.start_session(drafts.create(DraftGraph(), "agent", "ana"), who="ana")
    seq = loop.add_person_turn(session_id, "gene counts")
    loop.run_turn(session_id, seq, transport=Limited())
    assert _turn(session_id, seq).state == "failed" and waits == []


def test_old_tool_results_are_sent_as_stubs(clean, monkeypatch):
    """Step 2: history keeps the agent's tool calls and results, and a result older than the
    last three agent turns is sent as its tool and whether it worked, not its view."""
    import json

    session_id, _, _ = _started(monkeypatch, [_call("read_goal"), _say("First answer")],
                                text="the first thing")
    for words in ("the second thing", "the third thing", "the fourth thing"):
        seq = loop.add_person_turn(session_id, words)
        loop.run_turn(session_id, seq, transport=ScriptedAgentTransport([_say("ok")]))
    last = loop.add_person_turn(session_id, "and now")
    script = ScriptedAgentTransport([_call("read_goal"), _say("done")])
    loop.run_turn(session_id, last, transport=script)
    first, second = script.sent
    [old] = [json.loads(m["content"]) for m in first if m["role"] == "tool"]
    assert old == {"tool": "read_goal", "ok": True}, "the first turn's result is a stub"
    said = [m["content"] for m in first if m["role"] == "user"]
    assert said[0] == "the first thing"
    fresh = [json.loads(m["content"]) for m in second if m["role"] == "tool"][-1]
    assert "view" in fresh, "this turn's own result is whole"


def test_a_result_that_can_carry_sample_names_is_recorded_without_its_view():
    """Facts about a person's data are derived, never logged: the model reads a data view in its
    turn, and the record keeps only the tool and whether it worked."""
    from comeni_ai.agent.events import ToolReturned

    data = ToolReturned(turn=1, call_id="c", name="read_data", ok=True,
                        view={"kind": "data", "samples": ["patient_07"]})
    goal = ToolReturned(turn=1, call_id="g", name="read_goal", ok=True,
                        view={"kind": "goal", "wants": []})
    assert builder.stored(data).view is None
    assert builder.stored(goal) == goal


def test_a_read_facts_result_reaches_the_database_without_its_view(clean, monkeypatch):
    session_id, seq, script = _started(monkeypatch, [_call("read_facts"), _say("ok")])
    [result] = [e for e in record.events(loop.conversation_of(session_id))
                if e["kind"] == "tool_result"]
    assert result["name"] == "read_facts" and result["ok"] is True
    assert result["view"] is None
    [sent] = [m for m in script.sent[1] if m["role"] == "tool"]
    assert '"view"' in sent["content"], "the live turn read it whole"


def test_usage_carries_the_models_window_when_known(clean, monkeypatch):
    from comeni_ai.client import Usage

    monkeypatch.setattr(conversation, "context_window", lambda model: 128_000)
    usage = Usage(model="fake/test", duration_ms=1, input_tokens=900, output_tokens=12)
    session_id, _, _ = _started(monkeypatch, [AgentReply(text="ok", usage=usage)])
    [used] = [e for e in record.events(loop.conversation_of(session_id)) if e["kind"] == "usage"]
    assert (used["input"], used["window"]) == (900, 128_000)


def test_usage_has_no_window_when_the_model_is_unknown(clean, monkeypatch):
    from comeni_ai.client import Usage

    monkeypatch.setattr(conversation, "context_window", lambda model: None)
    usage = Usage(model="fake/test", duration_ms=1, input_tokens=900, output_tokens=12)
    session_id, _, _ = _started(monkeypatch, [AgentReply(text="ok", usage=usage)])
    [used] = [e for e in record.events(loop.conversation_of(session_id)) if e["kind"] == "usage"]
    assert used["window"] is None
