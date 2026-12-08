# One agent core and a Copilot-style chat

Step 2 of [the forge and agent rework](2026-12-08-forge-and-agent-rework-design.md). It builds
what [the Copilot audit](2026-12-08-obsidian-copilot-audit.md) recommends and the operator picked
on 2026-12-08 (see "The operator's answers" there). Plan: to be written once this is approved.

Status: draft for the operator's approval.

## Intent

The operator finds a command-line agent easier than Comeni's own, and likes Copilot for
Obsidian's chat. Two things need fixing:

- **The code is badly organized.** The builder's loop is one procedure (`_run_turn`,
  `mendel_api/agent/loop.py`). It mixes provider message shapes, database writes, screen blocks and
  tool dispatch, and special-cases tools by name. It only works for the builder. Its history is
  rebuilt from screen blocks, so the model loses its own earlier tool calls. The forge has a second
  AI stack (`services/forging_ai.py`).
- **The screen is thin.** No streaming (the page polls every 1.5 s), a trail that only counts
  steps, no way to see what a turn changed, no context meter, a bare input.

Success: the builder's chat looks and behaves like Copilot's (audit, "The screen, part by part"),
in Comeni's tokens, on an agent core that the forge (step 4), and in theory an outside agent, can
use without copying it.

## Goals

1. **One agent core in `comeni-ai`**, with no database or Mendel imports, that any agent
   description runs on.
2. **One event record per conversation.** It is what the model's history is built from, what the
   screen draws, and what a replay reads.
3. **Replies appear as the agent writes them**, through a server-sent event stream.
4. **One chat component** in the frontend:
   - folded activity lines and card kinds
   - cards pinned above the input
   - the new input (`+`, `@`, `/`, mode, context ring, send turning into stop)
   - the queue with withdraw and send now
5. **What a turn changed**, as a card and a diff of `pipeline.yml`, with Revoke for one change
   or the whole turn.
6. **Compaction by summary** instead of dropping turns past 20.
7. **An *Ask first* mode** beside today's *Review after*.

## Non-goals

- Moving the forge onto the core (step 4). This spec sketches the forge's description only to
  prove the contract fits it.
- Building an outside-agent backend. The contract allows one; none is built.
- Plan proposals (step 4).
- A model or effort picker in the chat. The input shows the purpose's model, read-only, and
  links to Settings.
- Tabs, saved-as-note chats, bookmarks, teammates, connectors.

## Anti-goals

- **A chat that hides what the AI chose.** Every AI choice stays tier 4, with its reason, flagged
  for review (CLAUDE.md, "Boundaries to preserve"). Streaming and folding change how it looks,
  not what is recorded.
- **Any copied Copilot code, CSS, icons or text.** Copilot is AGPL-3.0. Build from the audit's
  descriptions.
- **A second agent stack left beside the first.** When step 2 lands, the old loop and the old
  blocks are gone.

## Constraints

- Every change still goes through `mendel_api/services/changes.py`. The person's direct actions
  and the agent's writes are recorded the same way they are today.
- Model calls cross declared doors with typed payloads (`tests/guards/test_egress.py`). The
  builder's door stays `builder_agent`, and compaction uses it too (below).
- **The `builder_agent` payload grows, and stays typed.** History now carries tool calls and
  results, mentions and diff selections:
  - *Tool arguments* are typed as a union of the tools' input models, which are already Pydantic
    models.
  - *Tool results* are typed as the union of their views.
  - *Mentions* are ids.
  - *Diff selections* are new free text, added to `FREE_TEXT_FIELDS` with the guard's review.

  The guards that pin the door's field lists are updated in slice 1, deliberately, so the review
  they force happens once.
- Every model call is still an `ai_invocation` row.
- **Replays use recorded events.** The same inputs and recorded events must give the same output,
  and unordered collections are sorted before they are serialized.
- Vocabularies and states are closed. New event kinds, turn states and diagnostics are declared:
  states as enums, codes in `comeni_core/diagnostics.yml`.
- Tests never call a live model. They use `ScriptedAgentTransport`, extended for streaming.
- MCP (`mendel_api/agent/mcp.py`) keeps serving the same tools.
- The frontend uses Comeni's tokens (`frontend/src/tokens.css`) and motion rules. The look follows
  the audit's mapping: `--paper`/`--canvas` for backgrounds, `--line` for borders, `--ink` for
  text, `--ai` for AI marks.

## Approaches considered

- **A. Backend first, then the screen.** Each half lands working, but nothing visible for over a
  week, and event design mistakes surface late.
- **B. Thin slices, end to end.** Each slice crosses backend and screen; the first one streams the
  builder's replies in the new style. *Chosen by the operator (2026-12-08).*
- **C. A new stack beside the old, behind a switch.** Two stacks for weeks, reviewed all at once.
  Rejected: it is the duplication this rework removes.

Slices sit on stacked local branches, with one pull request at the end.

## Design

### The core (`packages/comeni-ai/src/comeni_ai/agent/`)

`comeni_ai/agent.py` becomes a package. Names are proposals; the plan fixes them.

- **`events.py`: the event kinds,** a closed, discriminated union. Each event carries `seq`
  (unique per conversation) and `turn` (the turn it belongs to):
  - `said`: the person's words, with mentions as ids
  - `text`: the agent's text, complete
  - `thought`: the agent's reasoning summary, when a provider returns one, and its duration
  - `tool_call`: id, name and arguments
  - `tool_result`: id, ok, the typed view as JSON, and the refusal code
  - `card`: a card a tool asked for: kind and payload (question, suggested command, permission)
  - `compaction`: the summary, the `seq` range it covers, and tokens before and after
  - `usage`: input, output and cached tokens, and the model's context window if known
  - `turn_end`: why the turn ended (answered, asked, waiting, stopped, limit, failed) and a code

  **The answer is plain text.** The `reply` tool goes, and a model reply with no tool calls is the
  answer. That way the answer streams like any text; an answer inside a tool call's JSON would
  arrive all at once. This needs a new prompt version, `builder.agent.v8`, measured against v7
  (see "Measuring").

  Text deltas are **not** events. They stream live (below) and are recorded once, as `text`, when
  the text is complete.
- **`tools.py`: a tool describes its own outcome.** It moves here from
  `mendel_api/agent/tools.py`: name, description, typed input, `run`, `writes`. It also gains an
  `outcome`, which says whether the result ends the turn (reply), asks the person (ask), or adds a
  card (a suggested command), and which card kind. The loop reads the outcome and never checks a
  tool's name. `ToolContext` becomes a protocol the agent's own context meets; Mendel's builder
  context keeps its draft fields. The registry is a `Toolset` value built by each agent
  description, not a global filled on import.
- **`backend.py`: the contract.** `Backend.run_turn(conversation, sink, controls)`. It emits
  events and text deltas to a `Sink`, checks `controls` for stop between steps, and returns when
  the turn ends. An outside agent would be another `Backend`: it would surface its own events, and
  reach Comeni's tools over MCP.
- **`loop.py`: `ComeniLoop`, the first backend.** It is today's loop without Mendel in it:
  1. build messages from the conversation
  2. call the transport, streaming
  3. for each tool call: run it (or, in *Ask first*, stop at a writing tool with a permission
     card)
  4. emit events
  5. repeat until an outcome or a limit ends the turn

  Limits stay `agent_max_steps` and `agent_max_tokens`, passed in.
- **`history.py`: what the model sees.** It turns the event record into provider messages, tool
  calls and results included. If there is a `compaction`, it sends its summary in place of the
  events it covers, then everything after.
- **Old tool results are trimmed by a fixed rule.** Results from turns older than the last 3 are
  replaced by a one-line stub naming the tool and whether it worked. The agent can call the
  tool again. The rule reads only the record, so a replay gives the same messages.
- **`Sink` (protocol)**, with `emit(event)` and `delta(turn, text)`. Mendel provides the
  implementation (below). Tests use an in-memory sink.
- **`AgentTransport` streams.** `converse` gains an optional `on_delta` callback. The LiteLLM
  transport sends `stream=True` and accumulates text and tool-call deltas into the same
  `AgentReply`. A provider or lane that can't stream, or fails to, returns the whole reply as one
  delta. `ScriptedAgentTransport` takes optional delta chunks per reply.

### An agent is a description (`mendel_api/agent/builder.py`)

The **builder's description** has:
- a name and actor (`builder-agent`)
- its prompt (`prompt.md`, id and version)
- its door (`builder_agent`) and model purpose
- its `Toolset` (today's read, change, build, data, ask, reply and console tools)
- its `/` commands
- how to make its `ToolContext`

The **forge's description (step 4, sketched to test the contract):**
- door `forge_drafting`
- tools: read a module file, read the registry, set a contract field (writes), run the tests,
  ask, reply
- commands: `/import <module>`

Its writes would go through the forge's own item writer. Nothing in the core needs changing for
it. If writing this sketch in full shows otherwise, the contract is wrong.

### The record and the stream (Mendel)

- **The table:** `agent_event(conversation_id, seq, turn_seq, kind, body JSON, at)`, unique on
  (conversation_id, seq). The conversation is today's `pipeline_authoring_session`. Its turns
  stay as envelopes (`pipeline_authoring_turn`: state, revisions, `ai_invocation_id`). The
  `blocks` column is dropped; the screen and the history both read events.
- **Existing conversations are migrated once**, so old chats still open. Old blocks map to events:
  message to `text`, tool line to `tool_call` plus a `tool_result` with its summary, ask and
  command to `card`, notice to `turn_end`. Their tool results are thin, which is fine for history.
  *Claude's call: the alternative, keeping old blocks readable beside events, leaves two shapes
  forever.*
- **The sink** writes each event to Postgres, then publishes it on Redis. It publishes deltas on
  Redis only. This is Wiener's pattern (`wiener_api/services/stream.py`): Postgres is the record,
  Redis is the fan-out, and losing a delta is survivable because the finished `text` is recorded.
- **The stream:** `GET /api/authoring/{session_id}/events/stream?after=<seq>`, as server-sent
  events. It sends recorded events after the cursor from Postgres, then follows Redis, including
  deltas. A page that reconnects resumes from its last `seq`. Polling stays as the fallback when
  the stream drops.
- **Stopping:** stop and send-now set a flag on the session in Redis. The loop checks it between
  steps and between streamed chunks. A stopped turn ends `stopped`, and the tool call in flight
  finishes first: a write is never cut in half.
- **The turn state vocabulary** (`TurnState`) gains `waiting` (for *Ask first*). Turn-end reasons
  are an enum.

### The chat (`frontend/src/chat/`)

One component, used by Build now and by the forge and Console later. It reads the stream, keeps
events in order, and draws them. The look follows the audit's "The screen, part by part"
throughout.

- **The reply:**
  - *Person and agent:* the person's message in a full-width box; the agent's text plain, with no
    bubble, growing as deltas arrive.
  - *Folded steps:* each run of steps between pieces of text folds into one muted line with a
    chevron. It summarises by family in Comeni's words, such as "Looked at the pipeline, read 3
    contracts, set 2 values, thought for 6s". A failed step turns the line `--needs-you`, with
    the count.
  - *While working:* the running step shows live.
  - *Footer:* "Worked for 1m 12s", with copy.
  - *AI marks:* an AI choice inside a fold keeps its AI mark and links to its step, as `ToolTrail`
    does today.
- **Card kinds** are registered per tool outcome: question, suggested command, permission, files
  changed and compaction. (The hand-over card in older notes was never built, and is not part of
  this step.) Every card has the same anatomy: an icon and title,
  a sentence, and actions on the right with the safe choice highlighted.
- **The action area:** cards waiting for the person (question, permission) are pinned above the
  input until answered, even while text streams. Several questions become tabs.
- **The input:**
  - *The box:* a placeholder that teaches the shortcuts.
  - *Its bottom row:*
    - `+` and `@` for mentions: steps, settings, samples, files of the analysis. They are sent as
      ids the agent resolves with its read tools.
    - The purpose's model, read-only, linking to Settings.
    - The mode: *Review after* (muted, the default) or *Ask first*.
    - Send, which turns into Stop.
  - *Above it:* the context ring. It fills by the last call's input tokens over the window, warns
    at 85%, and on hover shows "used / window (percent)". With an unknown window it shows the
    count only.
  - *Commands:* `/` lists `/compact` and the description's commands.
- **The queue lives on the server,** as it does today: `say` writes the person's turn and a pending
  assistant turn, and the advisory lock (#505) runs them in order. The screen draws pending
  person turns above the input as waiting messages.
  - *Withdraw* deletes a waiting person turn and its pending answer, while its job hasn't started.
    The job finds them gone and ends without a model call. Once started, it can only be stopped.
  - *Send now* stops the running turn, so the next waiting one starts.
  - *Joining:* waiting messages are not joined; they run in order, as today.
  - *Engine messages:* these, such as `data_scanned`, queue the same way and are not
    withdrawable.
- **Status:** a failed turn is a card with one action (Retry, Open Settings, Sign in). A turn that
  stopped early names the cause: the step limit, the token limit, or stopped by the person.

### What a turn changed

- **Recorded at the end of a turn:** if the decisions' revision moved, a `card` event of kind
  `files_changed` is written. It lists the decisions the turn changed (kind, subject, old value,
  new value, who: the AI or the person over MCP) and the `pipeline.yml` line counts.
- **The card:** "Changed the pipeline", with lines added and removed. It opens the diff.
- **The diff view:**
  - `pipeline.yml` before and after, rendered by value: a changed setting reads as its old value
    struck through and its new one highlighted, in place.
  - An AI choice carries its AI mark and its reason.
  - A strip marks where the changes are; "1 of N" with arrows steps through them.
  - The before text comes from the turn's starting decision revision, built the same way the saved
    file is.
- **Revoke one change restores what was there before the turn.** A retract clears a subject back
  to its rule (`decisions.py`), which would lose a value the person had set. So Revoke works on
  the subject's state as it was before:
  - If the subject had no decision, Revoke is a retract.
  - If it had one, Revoke sets that value again.

  Either way, it goes through `changes.apply` and is recorded as the person's. It is refused, with
  a declared code, if that subject changed since the turn.
- **Revoke all:** every change of the turn, in reverse order, refused as a whole if any changed
  since.
- **Only the turn's own changes are listed:** those made by the agent's tools during the turn
  (`who` is the agent). The person's direct edits during a turn are their own, and are not on the
  card.
- **Selection:** text selected in the diff becomes a mention badge in the input.

### Compaction

- **When:** on `/compact`, or automatically before a model call whose input would pass 75% of
  the window (the ring's number).
- **How:** a separate model call through the agent's **own door** (`builder_agent` for the
  builder), with a compaction purpose. Its payload is the conversation being summarised, and its
  reply is the summary text, validated. It is recorded as a `compaction` event and an
  `ai_invocation`.
- **Why not a new door:** the only door that may reach a sample name is `builder_agent`
  (`test_only_the_agent_door_can_reach_a_sample`, an operator decision of 2026-11-14). Compaction
  summarises the same conversation, so it uses the same door, and that boundary does not move.
- **Replays** use the recorded summary.
- **History:** the summary replaces the events it covers. The fixed window `agent_history_turns`
  and its `EARLIER` note go.
- **The chat** shows the compaction as a muted line, "Context compacted", with tokens before and
  after.

### *Ask first*

- **Where it lives:** the mode is per conversation (a session column) and persists.
- **The gate:** in *Ask first*, a tool with `writes=True` does not run. If one model reply calls
  several tools, the reads among them run at once. The writes wait together on **one**
  `permission` card, which lists each change with the agent's `because`. The turn ends `waiting`.
- **Allow:** runs the writes in order, records their results, and continues the turn as a new
  job.
- **Deny:** records a refused `tool_result` ("the person declined") for each, and the turn
  continues so the agent can adapt.
- **Typing a message while a card waits** counts as a deny, and the message is then answered.
- **What doesn't change:** read-only tools never ask, and tier-4 recording is the same in both
  modes.

## The slices

1. **Core, record, stream, streaming text, folded trail.** The builder runs on `ComeniLoop`
   through its description. Events replace blocks, and old chats are migrated. The stream is
   live. The new chat draws the reply with folded lines and the footer. The old loop, `blocks` and
   `ToolTrail` go.
2. **Cards and the input.** The card anatomy and kinds, the pinned action area, the new input
   (`@`, `/compact`, model shown, ring), the queue, stop and send now.
3. **What a turn changed.** The card, the diff view, Revoke one and all.
4. **Compaction.** The door, the summary, automatic and `/compact`, history from the summary.
5. ***Ask first*.** The mode, the `waiting` state, the permission card, allow and deny.

Each slice ends with targeted tests, `make check`, `make guards` (egress and construction), and
a browser walk of the builder's chat at desktop width, compared with the audit's description.

## Measuring

- *Before slice 1:* record a baseline with `tools/measure_prompts.py` on a fixed walk.
- *After slices 1 and 4:* measure again. History now includes tool calls and results, and
  compaction changes what is sent.
- *What is reported:* tokens per turn, cached share and refusal rate, as rates over several
  runs, not one.
- *The bar:* slice 1 may not raise median input tokens per turn by more than 25% over the
  baseline, nor the refusal rate at all. If it does, tighten the trimming rule (fewer recent turns
  kept whole) before moving on.

## Left to the builder

- *Names:* exact module and type names, and the event body fields beyond those listed.
- *Wiring:* how the frontend stream hook shares a cache with the existing session query.
- *Counting:* how the activity line counts families, as long as the wording is Comeni's.
- *Visual details:* within the audit's description and Comeni's tokens.
