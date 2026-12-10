# The forge as proposals: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the forge around a `Proposal` object driven by step 2's agent, starting with
slice 0: one generic conversation service that the builder, and later the forge, plug into.

**Architecture:** Slice 0 runs on `feat/chat-cards` (step 2's branch) before its PR. It gives a
conversation its own record (`agent_conversation`, owning turns and events). It splits the
Mendel-side runner into a generic service keyed on that record, plus a per-agent `AgentKind` and
a per-conversation `Subject`. The builder's draft is the first `Subject`. Slices 1–4 then build
the forge on `feat/forge-proposals`, rebased on top. Each is detailed here before it starts.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic, arq, Redis, pydantic; React and
TypeScript for later slices.

**Spec:** `docs/superpowers/specs/2026-12-10-forge-proposals-design.md`. Step 2's spec and plan
(`docs/superpowers/specs/2026-12-08-agent-and-chat-design.md`,
`docs/superpowers/plans/2026-12-08-agent-and-chat.md`) describe the runner this slice splits.

## Global Constraints

- CLAUDE.md applies: one pytest at a time; `make test-db` first; `make check` and `make guards`
  before a slice ends; diagnostics declared in `comeni_core/diagnostics.yml` and emitted with
  `coded()`; no live model in tests; `make client` after an API shape changes.
- Database tests run as
  `MENDEL_TEST_DATABASE_URL=postgresql+psycopg://mendel:mendel@127.0.0.1:5442/mendel uv run pytest <path> -q`
  (written `PYTEST <path>` below).
- Vocabularies are closed: the agent name is a `StrEnum` checked by a constraint, like
  `TurnState`.
- **No behaviour change in slice 0.** Every existing builder test and the builder's chat in the
  browser behave as before; only names, keys and module boundaries move.
- The generic service imports nothing from the builder (`agent/builder.py`, `agent/draft.py`,
  `services/decisions.py`). A guard test pins it.
- Old conversations keep their ids: a migrated builder conversation's id equals its session's
  id, so `ai_invocation` rows, Redis channels and provider cache keys stay valid. New
  conversations get fresh ids. Code always reads `session.conversation_id`, never assumes they
  are equal.

## Review Focus

1. An old conversation opened after the migration shows its whole history, its mode, and takes a
   new message. Pinned in Task 0.1's migration test and Task 0.5's walk.
2. Deleting a draft removes its conversation, turns and events, and clears the text of its
   invocations, including a reply landing during the deletion. Pinned in Task 0.5.
3. Withdrawing a message while its answer runs is still refused, and two turns of one
   conversation never overlap. The locks are now keyed on the conversation. Pinned in Task 0.3.
4. A page reconnecting after a reload follows the conversation's channel through the session
   URL it already uses. Pinned in Task 0.4.
5. A second agent kind runs a turn, waits under *Ask first*, compacts and withdraws without any
   builder code. Pinned by Task 0.3's stand-in kind.

---

## Slice 0: the conversation service (on `feat/chat-cards`)

### File map

| File | Responsibility |
|---|---|
| `mendel_api/models.py` | `AgentConversation` (new); `AgentTurn` (was `PipelineAuthoringTurn`); `AgentEvent` re-keyed; session gains `conversation_id`, loses `mode`; `AiInvocation.session_id` → `conversation_id` |
| `migrations/versions/<rev>_agent_conversation.py` | The move, keeping ids |
| `mendel_api/agent/kinds.py` (new) | `AgentKind`, `Subject` protocol, `Mark`, `KINDS` |
| `mendel_api/agent/conversation.py` (new) | The generic service: start, person turn, run turn, fail, withdraw, decline waiting, compaction, permit, mode, retry, sweep, working, invocations |
| `mendel_api/agent/draft.py` (new) | `DraftSubject`, the builder's `Subject` (from `loop.py`'s `_file`, `_say_what_changed`, `_rebuild_after_failure`, `_sequence`) |
| `mendel_api/agent/builder.py` | Gains `BUILDER_KIND` |
| `mendel_api/agent/loop.py` | Shrinks to the builder's session-keyed entry points and the arq job |
| `mendel_api/agent/chat.py` | Keeps builder-only verbs (data scans, choices, review, answer); generic verbs delegate |
| `mendel_api/agent/record.py`, `follow.py`, `view.py` | Keyed on the conversation id |
| `mendel_api/services/deletion.py` | Deletes conversations |
| `tests/agent/test_conversation.py` (new) | The service with a stand-in kind |

### Task 0.1: The conversation record

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/models.py:365-485`,
  `packages/mendel-api/src/mendel_api/authoring/types.py`
- Create: `packages/mendel-api/migrations/versions/<rev>_agent_conversation.py` (down_revision
  `6d8b7436ebba`)
- Test: `packages/mendel-api/tests/infrastructure/test_agent_conversation_migration.py`

**Interfaces:**
- Produces:
  - `AgentName(StrEnum)` in `authoring/types.py`, with `BUILDER = "builder"` (the forge adds
    `FORGE` in slice 3).
  - `AgentConversation`, table `agent_conversation`, with columns:
    - `id` String(32) pk
    - `agent` (`_one_of(AgentName)`)
    - `mode` (`_one_of(AgentMode)`, default review_after)
    - `row_version` int
    - `who` String(200)
    - `created_at` timestamptz
  - `PipelineAuthoringSession.conversation_id`: String(32), FK `agent_conversation.id` RESTRICT,
    unique, not null.
  - `AgentTurn`, table `agent_turn`, renamed from `pipeline_authoring_turn`. Its `session_id`
    becomes `conversation_id`, with an FK to `agent_conversation`. The unique index is
    `(conversation_id, seq)`.
  - `AgentEvent.session_id` becomes `conversation_id`, with an FK to `agent_conversation`.
  - `AiInvocation.session_id` becomes `conversation_id`, still with no FK.

- [x] **Step 1: Write the failing migration test** (pattern:
  `tests/infrastructure/test_turn_blocks_v3.py`, fixture `migration_database`)

```python
def test_a_session_becomes_a_conversation_with_the_same_id(migration_database):
    # at 6d8b7436ebba: one session "s1" (mode ask_first), two turns, three agent_event rows,
    # one ai_invocation with session_id "s1"
    migrate("upgrade", AFTER)
    assert conversation("s1") == {"agent": "builder", "mode": "ask_first"}
    assert session_conversation("s1") == "s1"
    assert turn_keys() == [("s1", 0), ("s1", 1)]          # agent_turn.conversation_id, seq
    assert event_keys() == [("s1", 0), ("s1", 1), ("s1", 2)]
    assert invocation_conversation() == "s1"
    migrate("downgrade", BEFORE)
    assert session_mode("s1") == "ask_first" and turn_count_old_table() == 2
```

- [x] **Step 2: Run it to see it fail.** `PYTEST packages/mendel-api/tests/infrastructure/test_agent_conversation_migration.py`.
  Expected: it fails with no `agent_conversation`.
- [x] **Step 3: Write the migration and models.** The upgrade:
  1. Creates the table.
  2. Inserts one conversation per session, with `id = session.id`, `agent='builder'`, the
     session's `mode`, `who` and `created_at`, and `row_version` 1.
  3. Sets `conversation_id = id` and makes it not null.
  4. Renames the turn table and columns, and re-points the FKs.
  5. Renames the invocation column.
  6. Drops `session.mode`.

  The downgrade reverses each step. Constraint names go through `op.f()` (the double-prefix
  lesson from step 2).
- [x] **Step 4: Rebuild the test databases and run the test.** Run `make test-db`, then the same
  command. Expected: PASS.
- [x] **Step 5: Commit.** `git commit -m "feat(mendel): a conversation is its own record"`.
  Code that still uses the old names is fixed in 0.2–0.4, so this commit may leave other tests
  red. Note it in the ledger.

### Task 0.2: The record keyed on the conversation

**Files:**
- Modify: `agent/record.py`, `agent/follow.py`
- Test: `tests/agent/test_record.py`, `tests/agent/test_stream.py`

**Interfaces:**
- Consumes: 0.1's models.
- Produces, with the same signatures as before but taking `conversation_id` in place of
  `session_id`:
  - `EventStore.append(conversation_id, event, at)`
  - `events(conversation_id, after=-1)`
  - `typed(conversation_id, before_turn=None)`
  - `delete_turn(conversation_id, turn)`
  - `PostgresRedisSink(conversation_id, store=None, kept=...)`
  - `RedisControls(conversation_id)`
  - `request_stop`, `clear_stop`
  - `channel(conversation_id) -> "agent:<id>"`
  - `following(conversation_id, after, ...)`

  `append` locks and bumps `AgentConversation.row_version`, no longer the session's.

- [x] **Step 1: Update the two tests' fixtures** to create a conversation and pass its id. Add
  `test_appending_bumps_the_conversation_not_the_session`.
- [x] **Step 2: Run** `PYTEST packages/mendel-api/tests/agent/test_record.py`. Expected: the new
  test fails.
- [x] **Step 3: Re-key `record.py` and `follow.py`.** `follow._working` reads `AgentTurn` by
  conversation.
- [x] **Step 4: Run both test files.** Expected: PASS.
- [x] **Step 5: Commit.** `refactor(mendel): the record is keyed on the conversation`

### Task 0.3: `AgentKind`, `Subject` and the generic turn

**Files:**
- Create: `agent/kinds.py`, `agent/conversation.py`, `agent/draft.py`,
  `tests/agent/test_conversation.py`
- Modify: `agent/builder.py`, `agent/loop.py`

**Interfaces:**
- Consumes: 0.2's record.
- Produces (`agent/kinds.py`):

```python
@dataclass(frozen=True)
class Mark:
    """What a subject noted before a turn, handed back after it."""
    data: dict

class Subject(Protocol):
    def revision(self) -> int: ...                        # turns' base_revision
    def tool_context(self, conversation_id: str, who: str) -> object: ...
    def before_turn(self) -> Mark: ...
    def after_turn(self, sink, seq: int, mark: Mark, ended: TurnEnd) -> None: ...
    def changed_since(self, mark: Mark) -> bool: ...     # whether Retry goes on (Task 0.4)

@dataclass(frozen=True)
class AgentKind:
    name: AgentName
    description: AgentDescription          # comeni_ai.agent.describe
    kept: Callable[[Event], Event]          # what the record keeps (builder: `stored`)
    admit: Callable[[list[Event]], None]    # the door check before every call
    person: Callable[[Said], str]           # the person's words as the model reads them
    annotate: Callable[[str], Callable]     # conversation_id -> annotate hook
    subject: Callable[[str], Subject]       # conversation_id -> its subject

KINDS: dict[AgentName, AgentKind]           # filled by builder.py: {BUILDER: BUILDER_KIND}
```

- Produces (`agent/conversation.py`), each keyed on `conversation_id`:
  - `start(kind: AgentName, who: str) -> str`
  - `add_person_turn(conversation_id, text, *, mentions=None, extra=None) -> int`
  - `run_turn(conversation_id, seq, transport=None, resume=None) -> str`
  - `fail(conversation_id, seq, text)`
  - `withdraw(conversation_id, person_seq)`
  - `decline_waiting(conversation_id)`
  - `turn_key(conversation_id)`, `answer_key(conversation_id, seq)`
  - `cache_key(conversation_id) -> sha256("comeni-<agent>:<id>")[:32]`

  `cache_key` keeps the builder's value unchanged for migrated conversations. The compaction
  helpers and `_Invocations` move here too. `_Invocations` writes `agent=kind.name`,
  `conversation_id`, and `kind.description.toolset.digest()`.
- Produces (`agent/draft.py`): `DraftSubject(draft_id: str, session_id: str)`, implementing
  `Subject`:
  - `revision` is `decisions.revision`.
  - `tool_context` returns today's `ToolContext`.
  - `before_turn` notes `decision_sequence` and `pipeline.yml`.
  - `after_turn` rebuilds after a failed turn that changed decisions, then emits the
    `files_changed` card. That's today's `_rebuild_after_failure` plus `_say_what_changed`,
    unchanged.
- The design's other `Subject` duties, revoke and what `@` can mention, stay builder routes in
  slice 0. They join the protocol in slice 3, when the forge needs them (YAGNI until then).
- `loop.py` keeps the builder's session-keyed entry points, so routes and the 100 test call sites
  stay:
  - `start_session(draft_id, *, who)` creates the conversation and the session.
  - `add_person_turn(session_id, text, console=None, *, mentions=None)`
  - `run_turn(session_id, seq, transport=None, resume=None)`
  - `run_builder_turn` (the arq job)
  - `conversation_of(session_id) -> str`

  Each resolves `conversation_id` and calls `conversation.*`.

- [x] **Step 1: Write `test_conversation.py` with a stand-in kind.** The kind is `NOTES`: a
  subject holding a dict in memory, one write tool `note(text)` and one read tool
  `read_notes()`. Its turns are scripted with `ScriptedAgentTransport`. Register it in `KINDS`
  for the test only, with `AgentName` monkeypatched or a test-only member. Tests:
  - `test_a_turn_runs_and_the_subject_sees_before_and_after`: `after_turn` receives the `Mark`
    from `before_turn`, and the turn ends `answered`.
  - `test_ask_first_waits_and_resume_goes_on`: with `mode` ask_first, a `note` call leaves the
    turn `waiting`. `run_turn(..., resume=True)` runs the call, and the subject's dict has it.
  - `test_withdraw_is_refused_once_the_answer_has_begun`: hold `answer_key` from another
    connection; `withdraw` raises `LookupError` with `MI0232`.
  - `test_two_turns_of_one_conversation_do_not_overlap`: pin the `turn_key` lock as today's
    `test_loop` does.
  - `test_compact_summarises_through_the_kinds_door`: `/compact` emits `Compacted`, and the
    invocation row has `agent` = the stand-in's name.
  - `test_a_failed_turn_ends_failed_with_MI0220`: a transport that raises ends `failed`, coded.
- [x] **Step 2: Add the boundary guard** `test_the_service_imports_nothing_of_the_builder`. It
  parses `agent/conversation.py` and `agent/kinds.py` with `ast` and asserts no import of
  `mendel_api.agent.builder`, `.draft`, `.chat`, `.direct` or `mendel_api.services.decisions`.
- [x] **Step 3: Run** `PYTEST packages/mendel-api/tests/agent/test_conversation.py`. Expected:
  every test fails on imports.
- [x] **Step 4: Move the generic code from `loop.py` into `conversation.py`, and the builder
  parts into `draft.py` and `BUILDER_KIND`.** `_run_turn` asks the kind for its subject and
  hooks. It calls `before_turn` before `ComeniLoop.run_turn` and `after_turn` after it, in
  today's order. Refusals keep their codes.
- [x] **Step 5: Run the new file, then each existing agent test file one at a time:**
  `test_loop`, `test_ask_first`, `test_compaction`, `test_turn_changes`, `test_tool_errors`,
  `test_change_tools`, `test_record`, `test_stream`. Expected: all PASS, with only fixture
  changes where a test read `record.events(session_id)`; those now pass
  `loop.conversation_of(session_id)`.
- [x] **Step 6: Commit.** `refactor(mendel): one conversation service, with the builder as its first kind`

### Task 0.4: The chat verbs, routes and view

**Files:**
- Modify: `agent/chat.py`, `agent/view.py`, `routes/authoring.py`, `worker.py`
- Test: `tests/agent/test_agent_routes.py`, `tests/agent/test_ask_first.py`

**Interfaces:**
- Consumes: 0.3's service and `loop.conversation_of`.
- Produces:
  - `conversation.permit(conversation_id, seq, allow) -> bool`
  - `conversation.set_mode(conversation_id, mode)` (on `AgentConversation.mode`)
  - `conversation.retry(conversation_id, seq) -> bool`
  - `conversation.sweep(conversation_id)`
  - `conversation.working(turns) -> bool`

  `retry` decides whether to go on through `Subject.changed_since(mark)` (declared in 0.3),
  replacing `chat._changed_something`. The builder's version is `decisions.changes_since(...)`
  being non-empty. `chat.py` keeps `start`, `say`, `answer`, the
  data-scan verbs, `choices`, `unreviewed` and `review`, delegating the generic parts. The routes
  keep their session URLs and resolve the conversation once per request. The session view keeps
  `row_version` (the session's) and gains `conversation_version`. `mode` is read from the
  conversation.

- [x] **Step 1: Add the route tests**
  - `test_the_stream_follows_the_conversation_channel`: open `/events/stream` for a session and
    publish on `record.channel(conversation_id)`. The stream yields it.
  - `test_the_session_view_reports_the_conversations_mode_and_version`.
- [x] **Step 2: Run** `PYTEST packages/mendel-api/tests/agent/test_agent_routes.py`. Expected:
  the new tests fail.
- [x] **Step 3: Move the verbs, then re-point the routes, view and worker.** The arq job name
  `run_builder_turn` stays; its arguments are still `(session_id, seq, resume)`.
- [x] **Step 4: Run `test_agent_routes`, `test_ask_first`, `test_console`, `test_mcp` and
  `test_direct`, one at a time.** Expected: PASS. Then run `make client` and confirm only
  `conversation_version` was added to the generated types.
- [x] **Step 5: Commit.** `refactor(mendel): the chat's verbs run on the conversation`

### Task 0.5: Deletion, retention and the whole check

**Files:**
- Modify: `services/deletion.py`, the retention sweep that clears invocation text (find it by
  `response_cleared`), the `AiInvocation` insert listener in `models.py`, `diagnostics`
  (unchanged codes), the architecture model (`make architecture`)
- Test: the existing deletion tests (`tests/` name found with `rg -l delete_draft`), plus
  `test_a_reply_landing_during_deletion_keeps_no_text` re-pointed

**Interfaces:**
- Consumes: everything above.
- Produces:
  - `deletion.delete_draft` deletes the session, then its conversation's events, turns and
    conversation, and clears the invocation text by `conversation_id`.
  - The insert listener checks `agent_conversation` with `FOR SHARE`.

- [x] **Step 1: Re-point the deletion tests** to assert that the conversation, its turns and its
  events are gone, and that invocation text is cleared.
- [x] **Step 2: Run them.** Expected: they fail where code still names the session.
- [x] **Step 3: Update deletion, retention and the listener.**
- [x] **Step 4: Run the deletion tests, then `make check` and `make guards`.** Expected: both
  exit 0. Regenerate whatever `make check` reports stale (architecture model, diagnostics doc,
  openapi names).
- [x] **Step 5: Walk the builder in the browser.** Rebuild `api` and `web` on ports 8020/5433.
  Then:
  - open the yeast conversation (migrated) and confirm its history and mode
  - send a message with a stand-in turn and watch it stream
  - use *Ask first* → Allow
  - withdraw a queued message
  - reload mid-turn and confirm the stream resumes
  - delete a scratch draft

  Record the walk in this plan.
- [x] **Step 6: Commit.** `refactor(mendel): deletion and retention follow the conversation`

### Then: finish step 2

- [ ] Run the v7/v8 measurement (`scratchpad/measure_agent.py`) once the operator's ChatGPT
  limit allows. Recreate the `wt-v8` worktree at `feat/chat-cards`' head and re-migrate
  `measure_v8` first. Record the result in step 2's plan. The bar: median input tokens per turn
  at most +25%, and no higher refusal rate.
- [ ] Final whole-branch review of `feat/chat-cards`, then one PR to `main`, opened only with the
  operator's go-ahead.

---

## Slice 1: the domain and store (on `feat/forge-proposals`, rebased)

Detailed before it starts. Its tasks, in order:

1. `proposals/` package: `Proposal` with its transition table, `ContractDraft` per module with
   the kept dependency graph (`DEPENDS`, `reopen`) and without the order gate (`_in_reach`,
   `next_piece`), the reason and state vocabularies, and the life events. Validation, assembly,
   checks and values are re-homed from `forging/`.
2. `UpdatePolicy.decide`: grouping by tool, cooldown, limit, ignore and pin per tool, and
   `Rebase` for a newer change. `state.Held` gains `sha` from `Upstream.sha`.
3. `ModuleHistory` with the nf-core git implementation (`files_at`, `diff`) and pegi3s declaring
   it has none.
4. `ProposalStore` on Postgres. Tables `forge_proposal`, `forge_proposal_module`, `forge_item`,
   `forge_revision` and `forge_proposal_event`; test runs and pull requests re-keyed. A migration
   converts the adaptations (5 in the dev database), with `depends_on` kept and reviews turned
   into events.
5. Use cases in `services/forge/`. `forging.py` and `forge_*.py` are removed once nothing calls
   them; `forging_ai.py` stays until slice 3.

## Slice 2: the screen

The dashboard (six tabs; *Ignored* and *Held* computed live) and the proposal page: the upstream
diff, the contract diff with *Accept* / *Change* / *Accept all unchanged*, then tests and the pull
request with *Publish*, *Merge* and *Close*. The old forge pages and components are removed.
Browser walk at 1440×900 and 1280×800.

## Slice 3: the agent

`AgentName.FORGE`, `FORGE_KIND` with a `ProposalSubject`, the `forge_agent` door and its guard
field lists, prompt `forge.agent.v1`, and the batch tools. Person-only verbs are kept off the
model and MCP. Opening a proposal starts a system turn, with the token budget as a test on
recorded turns. The MCP entry `open_proposal` is added. `forging_ai.py`, `forging/protocol.py`,
the forge's `comeni-flow` declaration and the old Assistant and Composer are removed.

## Slice 4: the background and the switch

The `run_policy` cron (at startup and daily), the forge settings and the ignore and pin editing,
and `COMENI_FORGE` / `make dev FORGE=on`. It ends with a test that an app started off registers no
forge route, job or MCP tool.

## Ledger

Rulings, deviations and walks are recorded here as the work goes.

### Slice 0 walk (2026-12-10, dev stack on 8020/5433, headless Chrome at 1440×900)

The dev database was backed up (`.run/backups/mendel-before-agent-conversation-2026-12-10.dump`)
and migrated to `a7c0e5f3b912`: 7 conversations, 44 turns. The workers were restarted; the AI
worker lists `run_agent_turn`.

- **The migrated yeast conversation** opens with its whole history, the review-after mode, and
  "172.4k tokens · 28 calls" (its model calls still found by the kept id).
- **A new conversation** (its id differs from its session's) waits under *Ask first* with the
  card pinned. Allow, clicked in the page, queued `run_agent_turn` in the AI worker. The held
  change ran, the next model call failed with the operator's usage limit (`MA0010`, resets
  14:16 UTC), and the builder's subject still posted *Changed the pipeline* with Revoke and
  rebuilt the canvas (HISAT2). Retry is offered.
- **A queued message** shows under "Sends when the agent finishes" with Withdraw and Send now;
  withdrawn through the route (204).
- **A streamed turn** (stand-in, played through the real sink on the conversation's channel)
  streams; a reload mid-turn picks the stream up again (the words before the reload arrive with
  the finished text, as designed), and it folds to "Read a step" with "Worked for 19s".
- **Deleting a draft** removed its conversation, turns and events; its 4 model calls stayed, with
  their text cleared.

Screenshots: `scratchpad/s0-*.png` (this session's scratchpad).
