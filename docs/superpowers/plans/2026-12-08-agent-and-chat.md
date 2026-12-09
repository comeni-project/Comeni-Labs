# Plan: one agent core and a Copilot-style chat (step 2)

> Executed by Claude in this session (CLAUDE.md: subagents only for review). Steps use
> checkboxes; tick them and record deviations at the end.

**Goal:** the builder runs on a reusable agent core in `comeni-ai`, records one event stream per
conversation, and streams into a Copilot-style chat.

**Architecture:** `comeni_ai.agent` (events, tools with outcomes, history, `ComeniLoop`, a `Sink`
protocol, a streaming transport) knows no database. Mendel supplies the builder's description, a
Postgres-plus-Redis sink, a stream route, and an `agent_event` table that replaces turn blocks.
The frontend gets one chat component in `frontend/src/chat/`.

**Tech:** Python 3.12, Pydantic, SQLAlchemy + Alembic, FastAPI `StreamingResponse`, Redis
pub/sub, LiteLLM streaming; React + TanStack Query, `EventSource`.

**Spec:** [2026-12-08-agent-and-chat-design.md](../specs/2026-12-08-agent-and-chat-design.md).
Audit for the look: [2026-12-08-obsidian-copilot-audit.md](../specs/2026-12-08-obsidian-copilot-audit.md).

Branches: `docs/forge-ai-rework` (docs), then one branch per slice stacked on it
(`feat/agent-core`, `feat/chat-cards`, `feat/turn-diff`, `feat/compaction`, `feat/ask-first`);
one PR at the end. Estimate: slice 1 four to five days; slices 2–5 two to three days each.

## Global constraints

- `comeni_ai` imports nothing from Mendel, SQLAlchemy or Redis.
- Every change goes through `mendel_api/services/changes.py`; AI choices stay tier 4 with `because`.
- Model calls cross `builder_agent` with typed payloads; every call is an `ai_invocation` row.
- No Copilot code, CSS, icons or copy (AGPL-3.0); the look follows the audit, in `tokens.css`.
- Closed vocabularies: event kinds, turn-end reasons and `TurnState` are enums; new codes go in
  `comeni_core/diagnostics.yml` and are emitted through `coded()`.
- Tests use `ScriptedAgentTransport`; never a live model. One pytest run at a time
  (`make test-db`, then `make test`); frontend `cd frontend && npx vitest run && npx tsc -b`.
- Generated clients are rebuilt with `make client`, never edited.
- Prompt changes are measured before and after with `tools/measure_prompts.py`, as rates.

## Review focus

1. A page that reconnects mid-turn: it must resume from its last `seq` without duplicating or
   losing text (finished `text` replaces streamed deltas for that turn).
2. A stream that drops while the worker keeps going: the page falls back to polling and still
   shows the finished turn.
3. A conversation migrated from old blocks: it opens, draws, and the next turn's history builds
   from it without error.
4. Two tabs on one session: both receive the same events; deltas for a turn do not interleave
   across turns.
5. A provider that cannot stream (the ChatGPT subscription lane, a local endpoint): the turn
   still completes, as one delta.

---

## Slice 1: core, record, stream, streaming text, folded trail

### Task 1: the core in `comeni-ai`

**Files:**
- Create: `packages/comeni-ai/src/comeni_ai/agent/__init__.py` (re-exports; keeps
  `from comeni_ai.agent import AgentTransport, ToolSpec, ToolCall, AgentReply,
  ScriptedAgentTransport` working)
- Create: `agent/transport.py` (today's `agent.py` contents, plus streaming), `agent/events.py`,
  `agent/tools.py`, `agent/history.py`, `agent/loop.py`, `agent/sink.py`
- Delete: `packages/comeni-ai/src/comeni_ai/agent.py`
- Test: `packages/comeni-ai/tests/test_agent.py` (keep), new `tests/test_agent_loop.py`,
  `tests/test_agent_history.py`

**Interfaces (produces):**
- `events.py`: `EventKind(StrEnum)` = said, text, thought, tool_call, tool_result, card,
  compaction, usage, turn_end. `TurnEnd(StrEnum)` = answered, asked, waiting, stopped, limit,
  failed. One Pydantic model per kind with `kind: Literal[...]`, `turn: int`; `Event` =
  discriminated union. Bodies:
  `Said(text, mentions: list[str] = [])`, `Text(text)`, `Thought(text, ms: int | None)`,
  `ToolCalled(call_id, name, arguments: dict)`, `ToolResult(call_id, name, ok, view: dict | None,
  refusal: str | None)`, `Card(card: str, body: dict)`, `Compaction(summary, first: int, last: int,
  before: int | None, after: int | None)`, `UsageEvent(input, output, cached, window: int | None)`,
  `Ended(reason: TurnEnd, code: str | None, text: str = "")`.
  (Seq is assigned by the sink's store, not by the core.)
- `tools.py`: `Outcome(StrEnum)` = continues, ends_turn, asks. `Tool(name, description, input:
  type[BaseModel], run: Callable[[Any, BaseModel], BaseModel], writes: bool = False, outcome:
  Outcome = continues, card: str | None = None)`. `Toolset(tools: Iterable[Tool])` with
  `specs() -> list[ToolSpec]`, `get(name) -> Tool | None`, `digest() -> str` (sha256 of sorted
  specs). `ToolResultOf(ok, view: BaseModel | None, refusal: str | None)`.
  `call(toolset, ctx, name, arguments) -> ToolResultOf` — the logic of today's
  `mendel_api/agent/tools.call` (refused arguments and coded engine refusals become results).
- `sink.py`: `class Sink(Protocol): def emit(self, event: Event) -> None; def delta(self, turn:
  int, text: str) -> None`. `class Controls(Protocol): def stopped(self) -> bool`.
  `MemorySink` and `NeverStop` for tests.
- `transport.py`: `AgentTransport.converse(..., on_delta: Callable[[str], None] | None = None)`;
  `LiteLLMTransport.converse` with `on_delta` streams (`stream=True`, rebuild with
  `litellm.stream_chunk_builder`, then `reply_of`); a streaming failure before the first chunk
  falls back to one non-streamed call. `ScriptedAgentTransport(replies, deltas: list[list[str]] |
  None = None)` calls `on_delta` with each reply's chunks (default: the whole text once).
- `history.py`: `messages(system: str, events: list[Event], *, keep_whole: int = 3) ->
  list[dict]` in the provider shape: `said` → user, `text` → assistant, `tool_call`s of one round
  → one assistant message with `tool_calls`, `tool_result` → tool message; the latest
  `compaction` replaces the events of turns `first..last`; results of turns older than the last
  `keep_whole` agent turns become `{"stub": true, "tool": name, "ok": ok}`.
- `loop.py`: `class ComeniLoop: def __init__(self, transport, access, toolset, *, max_steps: int,
  max_tokens: int, cache_key: str | None = None, record: Callable[[list[dict], AgentReply | None,
  str | None], None] | None = None)` and `run_turn(self, turn: int, system: str, events:
  list[Event], ctx, sink: Sink, controls: Controls) -> TurnEnd`. Retries a transient provider
  failure up to 3 times (1 s, 2 s waits, each try recorded) as today's `_conversed`.

- [x] 1. Move `agent.py` to `agent/transport.py`, add `agent/__init__.py` re-exports; run
      `uv run pytest packages/comeni-ai/tests -q` → all pass unchanged.
- [x] 2. Failing tests in `test_agent_loop.py` (with `MemorySink`, `ScriptedAgentTransport` and
      a two-tool `Toolset` built in the test):
      - `test_a_reply_without_tool_calls_ends_the_turn_answered` → events `[text, usage,
        turn_end(answered)]`.
      - `test_tool_calls_run_and_their_results_go_back` → second call's messages end with a tool
        message for each call id; events `tool_call, tool_result` in call order.
      - `test_a_tool_with_outcome_asks_ends_the_turn_asked_with_its_card` → `card` with the
        tool's `card` kind and its view as body, then `turn_end(asked)`.
      - `test_the_loop_never_checks_a_tool_by_name` → a tool named `reply` with
        `outcome=continues` does not end the turn.
      - `test_text_streams_as_deltas_then_is_recorded_once` → sink deltas `["Hel", "lo"]`,
        one `text("Hello")` event.
      - `test_a_stop_between_steps_ends_the_turn_stopped` → `Controls` stopped after the first
        round: no second model call, `turn_end(stopped)`.
      - `test_the_step_limit_ends_the_turn_limit` and `test_the_token_limit_ends_the_turn_limit`.
      - `test_a_transient_failure_is_tried_again_and_each_try_recorded`;
        `test_a_provider_failure_ends_the_turn_failed_with_its_code` (`MA0007`).
      - `test_a_tool_that_raises_ends_the_turn_failed_MI0220`.
- [x] 3. Failing tests in `test_agent_history.py`:
      - `test_history_keeps_tool_calls_and_results_in_provider_shape`.
      - `test_old_tool_results_become_stubs_after_three_turns` (results of turn 1 stubbed when
        turns 2–5 exist; turns 3–5 whole).
      - `test_a_compaction_replaces_the_turns_it_covers`.
      - `test_history_is_the_same_for_the_same_events` (call twice, equal; dict keys sorted in
        tool arguments JSON).
- [x] 4. Implement `events.py`, `tools.py`, `sink.py`, `history.py`, `loop.py`, streaming in
      `transport.py`; run the three test files → pass. Add a transport test
      `test_a_stream_that_fails_before_any_chunk_falls_back_to_one_call` with a fake `completion`.
- [x] 5. Commit: `feat(comeni-ai): an agent core with events, outcomes and streaming (#step2)`.

### Task 2: Mendel on the core

**Files:**
- Create: `packages/mendel-api/src/mendel_api/agent/builder.py` (the description),
  `agent/record.py` (store + Redis sink + controls), migration
  `migrations/versions/<rev>_agent_events.py`
- Modify: `agent/loop.py` (becomes: lock, build description, `ComeniLoop.run_turn`, record
  invocation, set turn state), `agent/tools.py` (delete `Tool`/`TOOLS`/`call`; keep views),
  `agent/read.py`, `change.py`, `build.py`, `data.py`, `ask.py`, `console.py` (export tool lists,
  no import-time registry), `agent/mcp.py` (serve `BUILDER.toolset`), `agent/chat.py`,
  `agent/view.py` (read events), `models.py` (`AgentEvent`; drop `PipelineAuthoringTurn.blocks`),
  `authoring/types.py` (`TurnState.WAITING`), `agent/prompt.md` (v8), `comeni_core/egress/agent.py`
  (payload grows), `tests/guards/test_egress.py`, `tests/fixtures/guard-ledger.md`
- Delete: `agent/reply.py`
- Test: adapt `packages/mendel-api/tests/agent/test_loop.py`, `test_mcp.py`, `test_console.py`,
  `test_agent_routes.py`, `test_keep_review.py`; new `tests/agent/test_record.py`,
  `tests/agent/test_migrate_blocks.py`

**Interfaces:**
- Consumes: Task 1's `ComeniLoop`, `Toolset`, `Tool`, `Outcome`, `Sink`, `Controls`, `history`.
- Produces: `BUILDER: AgentDescription` with `name="builder"`, `who="builder-agent"`,
  `door="builder_agent"`, `purpose=("builder", "agent")`, `prompt_id="builder.agent.v8"`,
  `toolset`, `commands=["compact"]`, `context(session_id) -> ToolContext`.
  `AgentDescription` is a frozen dataclass in `comeni_ai/agent/describe.py` (added in this task:
  `name, who, door, purpose, prompt_path, prompt_id, prompt_version, toolset, commands`) — the
  `context` factory stays Mendel's.
  `record.events(session_id, after: int = 0) -> list[dict]` (ordered by seq, each with `seq`).
  `record.EventStore.append(session_id, event) -> int` (seq; unique index
  `(session_id, seq)`). `PostgresRedisSink(session_id)`: `emit` appends then publishes
  `{"seq", ...event}` on `agent:{session_id}`; `delta` publishes `{"delta": text, "turn": n}`.
  `RedisControls(session_id).stopped()` reads key `agent:stop:{session_id}`; `request_stop`
  sets it with a 10-minute expiry; the loop clears it at turn start.
- Table `agent_event`: `id` serial PK, `session_id` FK `pipeline_authoring_session.id`
  RESTRICT, `seq` int, `turn_seq` int, `kind` string(16) checked against `EventKind`, `body`
  JSON, `at` timestamptz; unique `(session_id, seq)`.

- [x] 1. Failing `test_record.py`: `test_events_come_back_in_seq_order_after_a_cursor`;
      `test_two_appends_never_share_a_seq` (concurrent appends in two threads);
      `test_the_sink_publishes_each_event_with_its_seq` (fake Redis).
- [x] 2. Failing `test_migrate_blocks.py`: a turn with `message`, `tool`, `ask`, `command`,
      `notice` blocks and a person turn converts to `said, text, tool_call, tool_result, card,
      card, turn_end` in order, ids preserved in bodies; an empty pending turn converts to
      nothing.
- [x] 3. Write the migration: create `agent_event`; convert every turn's blocks with the
      function the test calls (`mendel_api/migration_data/agent_events_v1.py`); drop `blocks`.
      Run `make test-db` then the two test files → pass.
- [x] 4. Tools: each module exports its `Tool` list with outcomes: `ask` → `asks`, card
      `question`; `suggest_command` → `continues`, card `command`; everything else `continues`.
      Remove `reply` (tool and view kind `REPLIED`). Build `BUILDER.toolset` from the lists in a
      fixed order. MCP serves the same toolset plus `open_draft`; `test_mcp.py` passes.
- [x] 5. Prompt v8 in `prompt.md`: the answer is plain text when done; remove every mention of
      `reply`. Keep everything else from v7. `PROMPT_ID`/`PROMPT_VERSION` = v8.
- [x] 6. Payload: `AgentTurn` gains the agent's tool calls and results — add
      `ToolCallLine(name: Line, arguments: <union of tool input models>)` and
      `ToolResultLine(name, ok, view: <existing view union>, refusal)`; `AgentRequest.turns`
      becomes a list of `AgentTurn | ToolCallLine | ToolResultLine` in order, built by
      `history`'s inputs. Update `test_the_builder_agent_door_is_...` field lists and
      `test_only_the_agent_door_can_reach_a_sample` stays as is. Record the guard change in
      `tests/fixtures/guard-ledger.md` (the field-list test fails against the old payload first).
- [x] 7. Rewrite `loop.py`'s `run_turn` on the core; keep `run_turn(session_id, seq,
      transport=None) -> str`, the advisory lock, `start_session`, `add_person_turn`,
      `cache_key`, no-model refusal `MI0106`. Labels (`_LABELS`, `_DOING`) and `_node_of` move to
      `builder.py` and go into `tool_call`/`tool_result` bodies as `label`, `doing`, `node`.
      `ai_invocation.input_digests["tool_specs"]` = `BUILDER.toolset.digest()`.
- [x] 8. Adapt `test_loop.py` to read events instead of blocks; every existing behaviour test
      keeps its meaning except: `test_an_explicit_reply_ends_the_turn` and
      `test_reply_preserves_multiline_text_and_stops_the_tool_batch` are deleted (no reply tool);
      `test_a_long_conversation_sends_only_its_recent_turns` becomes
      `test_old_tool_results_are_sent_as_stubs`. Run `make test` for `tests/agent` → pass.
- [x] 9. `chat.py` and `view.py` read events: `working()` from turn states; `choices` and
      `unreviewed` unchanged (they read decisions). Session read returns
      `events: list[dict]` instead of turn blocks; turns keep `seq, role, state`.
- [x] 10. Commit: `feat(mendel): the builder runs on the agent core, recorded as events`.

### Task 3: the stream

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/routes/authoring.py`
- Test: `packages/mendel-api/tests/agent/test_stream.py`

**Interfaces:**
- `GET /api/authoring/{session_id}/events/stream?after=<seq>` (`operation_id="followAgentEvents"`,
  `text/event-stream`): sends recorded events after `after` (`id: <seq>` lines), subscribes to
  `agent:{session_id}`, forwards events with seq > last sent and every delta as
  `event: delta`; sends `event: idle` when no turn is pending, and keeps the connection open
  with a comment every 15 s. `POST /api/authoring/{session_id}/stop` (`stopAgentTurn`) sets the
  stop key.

- [x] 1. Failing `test_stream.py` with fake Redis: `test_the_stream_sends_recorded_events_after_the_cursor`;
      `test_a_published_event_already_sent_is_not_sent_twice`;
      `test_deltas_are_forwarded_as_delta_events`; `test_stop_sets_the_flag_the_loop_reads`.
- [x] 2. Implement; pass; `make client`.
- [x] 3. Commit: `feat(mendel): follow a conversation as server-sent events, and stop a turn`.

### Task 4: the chat (`frontend/src/chat/`)

**Files:**
- Create: `frontend/src/chat/useAgentStream.ts`, `chat/trail.ts` (events → render nodes →
  folded groups), `chat/summary.ts` (family summary), `chat/Chat.tsx`, `chat/Reply.tsx`,
  `chat/ActivityLine.tsx`, `chat/cards.tsx` (card kinds registry: `question` uses existing
  `AgentQuestion`, `command` the existing command card), `chat/chat.css` only if tokens can't
  express it
- Modify: `frontend/src/build/living/ChatPanel.tsx`, `analysis/run/ConsolePage.tsx` (use
  `Chat`), `build/living/useAuthoringSession.ts` (events in the query cache)
- Delete: `build/living/AgentThread.tsx`, `ToolTrail.tsx` and their tests once `Chat` covers them
- Test: `chat/trail.test.ts`, `chat/summary.test.ts`, `chat/useAgentStream.test.tsx`,
  `chat/Chat.test.tsx`

**Interfaces:**
- `useAgentStream(sessionId) -> { events: AgentEvent[]; streaming: Record<number, string>;
  connected: boolean }`: opens `EventSource` at `/api/authoring/{id}/events/stream?after=<last>`,
  appends events by seq (ignores seq ≤ last), accumulates deltas per turn, drops a turn's deltas
  when its `text` event arrives; on error closes and falls back to the session query's polling.
- `foldTrail(events) -> Node[]` where `Node = {type: "said"} | {type: "text"} | {type:
  "activity", members, summary} | {type: "card", kind}`; runs of `tool_call`/`tool_result`/
  `thought` between texts fold into one `activity`.
- `summarize(members) -> { line: string; failed: number }` in Comeni's words, by family:
  read (read_goal, read_pipeline, read_step, read_rules, read_facts, read_data, list_vocabulary,
  what_is_needed, find_tools) → "looked at the pipeline" / "read N contracts" etc.; change
  (writes) → "set N values" / "chose N tools"; build (resolve, compile) → "built the pipeline";
  thoughts → "thought for Ns". Exact phrases fixed by `summary.test.ts`.

- [x] 1. Failing tests: `trail.test.ts` (`folds consecutive steps between texts`,
      `a card breaks a run`, `a person message starts a new turn`); `summary.test.ts`
      (`counts distinct steps by family`, `a failed step is counted and named`,
      `reads "Worked" when only thinking under a second`); `useAgentStream.test.tsx`
      (`resumes after the last seq`, `drops deltas when the text arrives`,
      `falls back to polling on error`); `Chat.test.tsx` (`the reply grows as deltas arrive`,
      `an activity line opens to its steps`, `the footer says how long it worked`,
      `an AI choice inside a fold keeps its AI mark and step link`).
- [x] 2. Implement to the audit's look: person message full-width box on `--canvas` with
      `--line`; agent text plain on `--paper`; activity line muted (`text-ink-3`) with a chevron,
      `--needs-you` when a step failed; footer "Worked for 1m 12s" muted with copy; motion per
      `tokens.css` (`--ease`, `--t`).
- [x] 3. Wire `ChatPanel` and `ConsolePage` to `Chat`; delete `AgentThread`/`ToolTrail`; run
      `npx vitest run && npx tsc -b` → pass.
- [x] 4. Commit: `feat(frontend): one chat that streams, with folded activity lines`.

### Task 5: verify slice 1

- [x] 1. `make check` and `make guards` → pass (4406 passed; guards 9 + 84 passed), 2026-12-08.
- [x] 2. Browser walk, 2026-12-08, built app through nginx (`make dev`, desktop 1440×900): a
      migrated chat (96 events) opens and folds ("Read 2 steps, set a value, built the
      pipeline"); the page opens its stream (`events/stream?after=95`, 200); a failed turn shows
      its code, Retry and "Worked for". **Streaming was walked with a stand-in turn played through
      the real sink** (the ChatGPT subscription had reached its limit until 14:16 UTC): text grows
      word by word, the running step shows live, the step folds when the turn ends; a reload
      mid-reply resumes from the record and every text appears once. The throwaway analysis was
      deleted with its events.
- [ ] 3. Measure v7 vs v8 with `tools/measure_prompts.py` (needs a configured model): median
      input tokens per turn ≤ +25%, refusal rate not higher. If no model is available here, say
      so and leave the measurement for the operator's machine.

## Slice 2: cards and the input

Branch `feat/chat-cards`, stacked on `feat/agent-core`. Decided at slice 1's end: the input's
model slot shows the purpose's model read-only; the ring reads the last `usage` event, whose
`window` Mendel fills from LiteLLM's model information (unknown → count only); `/compact` joins
the `/` menu in slice 4, when it works.

- [x] 1. **Events only.** The Console's automatic read-only commands read `command` cards
      (`autoRuns(cards, handled, asked)`, ids `card-<seq>`); `AuthoringTurnView.blocks`, the
      projection (`record.blocks_of`, moved to `mendel_api_tests` as a reading aid for the loop
      tests), the old block types in `authoring/types.py` no longer read, and `fake.ts`'s
      converter go; the fixture is written as events. Tests: `autoRuns.test.ts` on cards; the
      Console test that a read-only command card runs once; `make client`.
- [x] 2. **Card anatomy and the action area.** `chat/Card.tsx` (icon and title header, a sentence,
      actions on the right with the safe one primary); the question becomes a card; cards that
      wait for the person (question, later permission) are drawn in an area pinned above the
      composer until answered, not in the scroll; several waiting questions become tabs.
      Tests: `Card.test.tsx` (anatomy, primary action), `Chat.test.tsx` ("a waiting question is
      pinned above the input, not in the thread"; "two questions are tabs, and answering one
      moves to the next").
- [x] 3. **Context window.** `ComeniLoop(window=…)` from `litellm.get_model_info(model)
      ["max_input_tokens"]` (any failure → `None`), so `usage` events carry it. Test:
      `test_usage_carries_the_models_window_when_known` and `…_none_when_unknown`.
- [x] 4. **The input.** `chat/Input.tsx` replaces `Composer`: placeholder "Ask anything · @ to
      point at a step · / for commands"; bottom row `+`/`@`, the model (read-only, links to
      Settings), send ↔ stop (`POST …/stop`); above it the ring (`chat/ContextRing.tsx`: last
      `usage.input / usage.window`, warns at 85%, title "used / window (percent)", count only
      without a window); `@` menu lists the pipeline's steps and settings and the analysis's
      samples, inserts a mention badge, and the message carries `mentions: string[]` (ids) to
      `say` → `Said.mentions`. Backend: `SayRequest.mentions`, `add_person_turn(mentions=…)`.
      Tests: `Input.test.tsx` (badge inserted and sent as ids; stop shown while working with an
      empty box; ring warns at 85%; count only without a window), `test_mentions_reach_said`.
- [x] 5. **The queue.** Pending person turns after the running one are drawn above the input as
      waiting messages, each with withdraw; `DELETE /pipeline/authoring/{id}/turns/{seq}`
      removes a person turn and its pending answer while the answer's job has not started
      (refused `MI0228` otherwise); the job finds its turn gone and ends without a model call;
      send now = stop. Tests: `test_withdraw_removes_a_waiting_message_and_its_answer`,
      `test_withdraw_is_refused_once_the_answer_started`, `test_a_withdrawn_turns_job_calls_no_model`,
      `Chat`/`Input` test for withdraw.
- [x] 6. **Failure with one way forward.** A failed turn's end is a card: `MI0106` → "Open
      Settings" (link), a usage limit → its reset time and Retry, anything else → Retry.
      Test in `Chat.test.tsx`.
- [x] 7. Verify: targeted tests, `make check`, `make guards`, browser walk (stand-in turns where
      no model answers), plan ticked and deviations recorded.

## Slice 3: what a turn changed

Decided now: at turn end, if `decisions.revision` moved, emit `card("files_changed", {changes:
[{kind, subject, before, after, who}], added, removed})` listing only changes whose `who` is the
agent; before-file from the turn's `base_decision_revision`. Diff view renders `pipeline.yml`
by value with AI marks and reasons, a change strip and "1 of N". Revoke one: before had no
decision → retract; else re-set before's value; via `changes.apply`, recorded as the person's;
refused with a new code if the subject changed since. Revoke all: reverse order, all-or-nothing.
Diff selection → mention badge.

## Slice 4: compaction

Decided now: `/compact` or auto before a call whose input would pass 75% of the window; a
separate call through `builder_agent` with purpose `compaction`, payload = the turns covered;
reply validated as text; `compaction` event + `ai_invocation`; `history` uses the latest; chat
line "Context compacted · 41k → 6k". Remove `agent_history_turns` and `EARLIER`.

## Slice 5: Ask first

Decided now: `pipeline_authoring_session.mode` (`review_after` default | `ask_first`); in
`ask_first`, writes in a model reply wait on one `permission` card (reads run at once), turn ends
`waiting` (`TurnState.WAITING`); allow runs them in order and continues as a new job; deny
records refused results and continues; a message while waiting is a deny. Mode picker in the
input: muted *Review after*, `--needs-you`-tinted *Ask first*.

## Deviations

- Slice 1, task 1: event classes are `Said, Text, Thought, ToolCalled, ToolReturned, Card,
  Compacted, Used, Ended` (not the plan's `ToolResult`/`Compaction`/`UsageEvent`), so the core's
  `tools.ToolResult` keeps its name. The loop takes `admit`, `person` and `wait` hooks besides
  those planned. `AgentDescription` lives in `comeni_ai/agent/describe.py`. Streaming moved into
  `client._answer` because `tests/guards/test_no_live_model.py` forbids naming the live transport
  in a test.
- Slice 1, task 2: **the `builder_agent` payload did not grow.** The agent's own tool calls are
  model output sent back to it (as within a turn before); results were already declared
  (`AgentRequest.results`). `admit` builds `AgentRequest` from the record before every call, so
  the door's typing still checks what crosses. `RepliedView` was removed with the `reply` tool.
- Slice 1, task 2: **a result whose view can carry sample names is recorded as a stub**
  (`builder.stored`, kinds found by their `Mark.SAMPLE` fields): the record would otherwise log
  facts about a person's data. The live turn still reads it whole. Guard evidence in
  `tests/fixtures/guard-ledger.md`.
- Slice 1, task 2: `TurnState.WAITING` moved to slice 5 (it changes a CHECK constraint and
  nothing in slice 1 uses it).
- Slice 1, tasks 2 and 4: **the old `blocks` shape stays in the session read, projected from
  events** (`record.blocks_of`). Besides the thread, the pipeline file, step cards, optional
  inputs and the Console's automatic read-only commands read it; slice 2 moves them to events and
  removes the projection.
- Slice 1, task 4: events carry their `at` (for "Worked for"); `frontend/architecture.yml` gains
  a `chat` component; tests get a quiet `EventSource` in `setupTests.ts`.
- Slice 2, task 2: **no question tabs.** The `ask` tool ends the turn after one question, so
  several waiting questions cannot happen; tabs would never show.
- Slice 2, task 2: a suggested command's safe action is *Insert*, now the primary button; *Run in
  the shell* is secondary (the card anatomy's "the safe choice is primary").
- Slice 2, task 4: **`@` points at steps and their settings only**, not samples or files: a file
  is a path, and a sample name would be logged in the record. The `/` menu waits for slice 4
  (`/compact` is the first command). The session view names the builder's model.
- Slice 2, task 5: withdrawal is made safe by **a per-answer advisory lock** (`loop.answer_key`)
  that a turn holds while it answers and withdrawal only tries; whether a job "started" was the
  wrong test, since a queued job runs and waits on the session lock.
- Slice 2, walk (2026-12-09, built app, stand-in turns): the input, the `@` menu over a real
  pipeline's steps and settings, badges, the model link, the ring (86%, warning), the pinned
  question, the failure card, the queue and withdraw all as designed. **Found and fixed**: an
  idle page never saw turns added by someone else; a live event for an unlisted turn now makes
  it read the session again. `make check` (4416 passed) and `make guards` green.
- Slice 3, on `feat/chat-cards` (not a separate branch; one PR at the end either way). **Revoke
  goes through `changes.restore` → `decisions.restore`**, one generic function over the families
  in `_FIELDS`: a subject is written back as it stood at the turn's starting decision sequence
  (the card carries `since`), or withdrawn if it had nothing, as the person's; all or nothing,
  `MI0233` if any changed again since. `DecisionChange` has per-kind fields that a revoke would
  have had to reconstruct family by family. Facts the agent recorded (the `fact` family, written
  through observations) are not listed or revocable in this slice.
- Slice 3: `pipeline.yml` before and after come from **the session's blueprint**, not
  `drafts.preview`, which reads "outdated" (empty) after a turn's own build in some states.
- Slice 3, walk (2026-12-09, a scripted turn through the real loop on the example goal): the card
  lists "Tool for alignment.bam", the rule's choice struck through, HISAT2 highlighted, the
  agent's reason; Show the file marks 36 changes with the strip and stepper; Revoke puts STAR
  back and the canvas rebuilds; a second Revoke is refused with `MI0233`. Fixed on the way: the
  subject's raw JSON key and "not set" for a rule's choice. `make check` (4423 passed) and
  `make guards` green.
- Slice 4: `/compact` is a person turn whose answer summarises instead of calling the agent; a
  turn whose last call filled more than 75% of the window summarises everything before the
  person's new words first. The summary is one call through `builder_agent` with its own prompt
  (`compaction.md`, `builder.compaction.v1`) and a new builder purpose, `compaction` (migration);
  empty → `MI0234`; an automatic one that fails lets the turn answer from the whole history. The
  door's payload (`request_of`) carries the summary in place of what it covers, as history does.
  `agent_history_turns` is gone. The context ring drops to a compaction's size. Walked with a
  scripted summary (2026-12-09); `make check` (4430 passed) and `make guards` green.
- Slice 5: the mode is `pipeline_authoring_session.mode` (`AgentMode`, migration) set by
  `POST …/mode`; a held turn is `TurnState.WAITING` (migration); allow or deny is
  `POST …/turns/{seq}/permission` (`MI0235` for a turn not waiting) and resumes the same turn as a
  new job with the same job id, so the sweep recognises it. **Allow is the primary button** (a
  one-time permission, as Copilot does), Deny secondary. Walked 2026-12-09: the switch, the pinned
  card with the agent's reason, and Allow applying the change; the real model then hit the usage
  limit, as expected. `make check` (4440 passed + the regenerated architecture) and `make guards`
  green.
- **Not measured yet.** The v7/v8 measurement (operator's choice: once, after slice 4) is set up
  in two worktrees (`main` and this branch) with their own databases, but the ChatGPT Plus
  account's weekly usage limit is reached (resets about 2026-12-10, 14:16 UTC). Every attempt
  failed before spending tokens.

## Deferred minors, fixed (2026-12-09)

- A change held in *Ask first* read "Chose a tool" before it was allowed: it reads "waiting for
  your OK on a change", and its step "waits for your OK".
- A turn that changed the pipeline and then failed left the canvas stale: it rebuilds, as after a
  person's change. Retry on a turn that already changed something goes on from its record instead
  of starting again (a turn that changed nothing still starts again).
- Revoke stayed offered on changes already taken back: the session read names the revocable
  revisions (`revocable`), and the card says "changed since" for the others.
- Facts the agent recorded are listed on "Changed the pipeline" with their observed value, and
  revocable (`_REVOCABLE`, `_GONE` in `decisions.py`: a fact's field is its observation).
