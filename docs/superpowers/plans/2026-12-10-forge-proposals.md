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

## Slice 1: the domain (on `feat/forge-proposals`)

**Ruling (2026-12-10): slice 1 is the pure domain only; the store, migration, use cases and
removal move to slice 2.** The old forge services (`services/forging.py`, `forging_ai.py`,
`forge_*.py`) and pages all read the adaptation tables. Reshaping those tables in slice 1 would
mean either adapters the design rules out or a red `make check` until slice 3. Slice 1 adds the
new domain beside `forging/`, touching nothing that runs. Slice 2 then cuts over in one piece:
tables, migration, use cases, routes, screen, and deleting the old code (AI drafting returns in
slice 3 with the agent). Cost if wrong: `forging/model.py` and `proposals/draft.py` hold
near-identical item types until slice 2 deletes the old one.

### File map

| File | Responsibility |
|---|---|
| `mendel_forge/proposals/__init__.py` | Package docstring |
| `mendel_forge/proposals/draft.py` | `ContractDraft`: one module's items with their append-only revisions; `apply`; the dependency graph and re-opening; no order gate, no questions piece |
| `mendel_forge/proposals/proposal.py` | `Proposal`, `Reason`, `State`, `ProposalEvent`, the transition table |
| `mendel_forge/proposals/policy.py` | `decide`: which updates to open or rebase |
| `mendel_forge/history.py` | `ModuleHistory` protocol, `ModuleDiff`, `NoHistory` |
| `mendel_forge/nfcore/history.py` | `NfCoreHistory`, git over the blobless clone |
| `mendel_forge/state.py` | `Held` gains `sha` and `tool` |
| `comeni_core/diagnostics.yml` | `MF0535`, `MF0536` |
| `packages/mendel-forge/tests/test_proposal_*.py` | One file per module above |

Test command for the slice: `uv run pytest packages/mendel-forge/tests -q` (no database).

### Task 1.1: `ContractDraft`

**Files:** create `proposals/__init__.py`, `proposals/draft.py`,
`tests/test_proposal_draft.py`.

**Interfaces:**
- Produces (`proposals/draft.py`):
  - `Piece(StrEnum)`: `contract, parameters, vocabulary, rules, tests, measurers` (no
    `questions`).
  - `Actor`, `Move`, `Status`, `Revision`, `Item`, `Command`, as in `forging/model.py`, without
    `ANSWER`.
  - `KEY`: today's grammar without `questions`.
  - `DEPENDS`: today's, without `QUESTIONS`.
  - `ContractDraft(items: dict[str, Item] = {})`, frozen, with:
    - `apply(command) -> ContractDraft`: today's `rules.apply` without `_in_reach`. A
      registry or AI proposal may create any item in any order; decisions stay a person's
      (`MF0505`); a stale `expected` is refused (`MF0506`).
    - `values() -> dict[str, JsonValue]`: the value of every item not `removed`.
    - `unresolved() -> list[str]`: sorted keys whose status is neither `approved` nor
      `removed`.
    - `reopen(piece) -> ContractDraft`: decided items of every piece downstream of `piece` go
      `reopened`.

- [x] Step 1: Port the rules tests that still hold (the AI cannot approve; a person's write
  counts at once; reject restores an approved value; stale commands; key grammar; `tests:none`
  refused). Add:
  - `test_an_ai_proposal_may_create_any_piece_in_any_order`: drafting `measurers:measurer:x`
    on an empty draft succeeds.
  - `test_changing_a_decided_port_reopens_decided_parameters_and_tests`: values kept, status
    `reopened`.
  - `test_values_skip_removed_items_and_unresolved_lists_what_waits`.
- [x] Step 2: Run them. Expected: they fail on the missing import.
- [x] Step 3: Implement `draft.py`, copying from `forging/model.py` and `forging/rules.py`
  minus the order gate and questions.
- [x] Step 4: Run them. Expected: PASS.
- [x] Step 5: Commit `feat(forge): a contract draft without the piece order`.

### Task 1.2: `Proposal`

**Files:** create `proposals/proposal.py` and `tests/test_proposal.py`; modify
`comeni_core/diagnostics.yml` (`MF0535`, `MF0536`) and run `make docs` for the diagnostics page.

**Interfaces:**
- Consumes: 1.1's `ContractDraft`, `Command`, `Piece`.
- Produces:
  - `Import()`, `Recreate()` and `Update(changes: tuple[ModuleChange, ...])`, where
    `ModuleChange(module, held, upstream)` holds commit shas. `Reason` is their union,
    discriminated by `kind`.
  - `State(StrEnum)`: `drafting, reviewing, in_review, merged, closed`.
  - `ProposalEvent`: frozen, `kind` one of `opened, drafted, assembled, assembly_failed,
    tested, published, merged, rebased, closed`, plus `data: dict`, `by: str | None`.
  - `TestOutcome(digest, passed: bool, says: str | None)`.
  - `Proposal` (frozen), with fields:
    - `id`, `tool`, `modules: tuple[str, ...]`, `reason`, `state`
    - `drafts: dict[str, ContractDraft]`
    - `assembly: str | None` (the digest)
    - `tests: TestOutcome | None`
    - `failure: str | None`
    - `pull_request: int | None`
    - `depends_on: tuple[str, ...]`, `opened_by`, `opened_at`

    Methods, each returning `(Proposal, list[ProposalEvent])`:
    - `open(id, tool, modules, reason, by, at, drafts=None)` (classmethod): starts `drafting`
      with an `opened` event.
    - `change(module, command)`: applies the command to that module's draft. It clears
      `assembly` and `tests`, and an `in_review` proposal goes back to `reviewing`. Refused
      (`MF0535`) when `merged` or `closed`, or for a module the proposal does not hold.
    - `drafted()`: `drafting` → `reviewing`.
    - `accept_unchanged(registry: dict[str, dict[str, JsonValue]], by)`: a person's `approve`
      on every `proposed` item whose value equals the registry's.
    - `assembled(digest, problems: list[str])`: sets `assembly`, or records `failure` and
      emits `assembly_failed`. A `drafting` proposal stays `drafting`.
    - `tested(digest, passed, says)`: kept only when `digest == assembly`. A failure is
      recorded in `failure`.
    - `ready() -> list[str]`: what stops publishing. Each module's `unresolved()`, "not
      assembled", or "tests have not passed for this assembly". Empty means it may publish.
    - `published(number, by)`: refused with `MF0536` unless `ready()` is empty;
      `reviewing` → `in_review`.
    - `merged(by)`: `in_review` → `merged`.
    - `close(why, by)`: any open state → `closed`.
    - `rebase(change: Update, touched: dict[str, set[Piece]])`: replaces the reason and
      re-opens each touched piece's decided items (and their dependents). It clears
      `assembly` and `tests`; `in_review` → `reviewing`.
  - `MOVES: dict[tuple[State, str], State]` is the whole table. Every method checks it first,
    and `test_the_table_covers_every_method_and_state` pins it.

- [x] Step 1: Write the tests:
  - `test_a_proposal_opens_drafting_and_goes_to_review_when_drafted`
  - `test_a_change_clears_the_assembly_and_its_tests`
  - `test_tests_of_an_older_assembly_are_ignored`
  - `test_publishing_is_refused_until_every_item_is_decided_and_tests_passed` (`MF0536`,
    listing what stops it)
  - `test_a_change_after_publishing_goes_back_to_review`
  - `test_accept_unchanged_is_the_persons_and_leaves_changed_items_waiting`
  - `test_rebase_reopens_only_what_the_new_change_touched`
  - `test_a_closed_or_merged_proposal_takes_no_change` (`MF0535`)
  - `test_the_table_covers_every_method_and_state`
- [x] Step 2: Run them. Expected: they fail on the missing import.
- [x] Step 3: Implement it and declare the two codes.
- [x] Step 4: Run them, then `make docs`. Expected: PASS, docs fresh.
- [x] Step 5: Commit `feat(forge): a proposal owns its life`.

### Task 1.3: `decide`, the update policy

**Files:** create `proposals/policy.py` and `tests/test_proposal_policy.py`; modify
`state.py` and its test.

**Interfaces:**
- Consumes: 1.2's `Update`, `ModuleChange`, `State`.
- Produces:
  - `state.Held` gains `sha: str` (from `stack.modules[key].upstream.sha`) and `tool: str`.
  - `tool_of(path: str) -> str` is the path's first segment (`star/align` → `star`).
  - `Upstream(path, commit, at: datetime)`.
  - `Settings(cooldown: timedelta = 3 days, limit: int = 3, ignored: frozenset[str],
    pinned: frozenset[str])`, keyed by tool. A pinned tool is held where it is: the
    operator's "pin" means "do not move it".
  - `OpenProposal(id, tool, state, changes: tuple[ModuleChange, ...])`.
  - `Open(tool, change: Update)` and `Rebase(proposal_id, change: Update)`.
  - `decide(held, upstream, settings, open_proposals, now) -> list[Open | Rebase]`. It is pure
    and its output is sorted.

  The rules:
  - A held module is changed when its upstream commit differs from its `sha`.
  - Changes are grouped by tool.
  - A tool waits while its newest change is younger than the cooldown.
  - An ignored or pinned tool is skipped.
  - A tool with an open proposal (`drafting`, `reviewing` or `in_review`) whose changes differ
    gets a `Rebase`; one that is unchanged gets nothing.
  - Otherwise it is an `Open`, oldest newest-change first, at most `limit` minus the number of
    open proposals.

- [x] Step 1: Write the tests (one each):
  - same commit means nothing
  - two samtools modules make one `Open`
  - a change younger than three days waits
  - ignored and pinned tools are skipped
  - the limit counts open proposals and keeps the oldest
  - an open proposal behind upstream gets a `Rebase`, and one up to date gets nothing
  - the same inputs give the same list

  Add `test_held_carries_the_commit_and_the_tool` to `test_forge_state.py`.
- [x] Step 2: Run them. Expected: they fail.
- [x] Step 3: Implement it.
- [x] Step 4: Run them. Expected: PASS.
- [x] Step 5: Commit `feat(forge): the update policy, pure`.

### Task 1.4: `ModuleHistory`

**Files:** create `history.py`, `nfcore/history.py` and `tests/test_proposal_history.py`.

**Interfaces:**
- Produces:
  - `FileChange(path, unified: str)`, `CommitNote(sha, at: datetime, subject)`, and
    `ModuleDiff(module, from_commit, to_commit, files: tuple[FileChange, ...],
    commits: tuple[CommitNote, ...])`.
  - `ModuleHistory(Protocol)`: `available: bool`; `files_at(module, commit) -> dict[str, str]`;
    `diff(module, from_commit, to_commit) -> ModuleDiff`.
  - `NoHistory`: `available = False`, and both methods raise `SourceUnavailable`. This is
    pegi3s's.
  - `NfCoreHistory(repo: Path)` runs `git ls-tree`/`git show` for `files_at`, and `git diff`
    with `git log --format=%H%x00%cI%x00%s` for `diff`. Paths sit under `PREFIX["nf-core"]`,
    and `--no-renames` is used as `_last_changes` does. File paths in the result are relative
    to the module.

- [x] Step 1: Write tests over the `upstream` fixture pattern in `test_forge_nfcore_source.py`
  (a local repo, then a commit changing `star/align/main.nf`):
  - `test_files_at_reads_a_module_as_it_was`
  - `test_diff_names_the_files_and_commits_between`
  - `test_a_module_untouched_between_commits_has_an_empty_diff`
  - `test_no_history_says_it_has_none`
- [x] Step 2: Run them. Expected: they fail.
- [x] Step 3: Implement it.
- [x] Step 4: Run them. Expected: PASS.
- [x] Step 5: Commit `feat(forge): read a module's history`.

Slice 1 ends with `make check` and `make guards`. There is no browser walk: nothing visible
changes.

## Slice 2a: the backend cut-over (on `feat/forge-proposals`)

Slice 2 is split: 2a is the backend, 2b the screen. **To stay green task by task**, 2a builds
the new store, use cases and routes on new tables beside the old ones. Its last task converts
the adaptations, re-keys tests and pull requests, and deletes the old forge code together.

**Ruling: the assembly digest leaves out who approved.** `write_layer` stamps the contract's
`provenance` (`approved_by`, `approved_at`). A proposal is assembled and tested on the AI's
values before anyone decides, so that stamp would change at publish and the tested files would
no longer match. The digest a test run records is therefore taken with `provenance` normalised.
Publishing re-assembles from the decided values, which are equal to what was tested, and
stamps the approver. Cost if wrong: a test result could cover a layer that differs from the
published one in more than its stamp. `test_the_digest_ignores_only_provenance` pins that it
differs in nothing else.

### Task 2a.1: Tables and `ProposalStore`

**Files:**
- `models.py`: add these tables, with a migration whose down_revision is the head:
  - `ForgeProposal`, table `forge_proposal`: `id`, `tool`, `source`, `reason` (Json),
    `state` (`_one_of(State)`), `assembly`, `tests` (Json), `failure`, `pull_request`,
    `depends_on` (Json), `opened_by`, `opened_at`, `row_version`, `conversation_id` (nullable
    FK to `agent_conversation`, used from slice 3)
  - `ForgeProposalModule`: `proposal`, `module`, `position`
  - `ForgeProposalItem`: `proposal`, `module`, `item`, `piece`, `status`, `current_n`
  - `ForgeProposalRevision`: today's columns, plus `module`, unique on
    `(proposal, module, item, n)`
  - `ForgeProposalEvent`: `proposal`, `seq`, `kind` (`_one_of(EventKind)`), `data`, `by`,
    `at`
- `services/forge/store.py`:
  - `load(id) -> Proposal`
  - `save(before: Proposal | None, after: Proposal, events) -> None`: writes only the new
    revisions and items whose status moved, like `forging._write`, and appends the events.
  - `lock(session, id)`: `FOR UPDATE`
  - `summaries() -> list[ProposalSummary]`
  - `open_proposals() -> list[OpenProposal]`
- Tests: `tests/forge/test_proposal_store.py`:
  - a proposal round-trips through `save` and `load`, revisions and events included
  - two saves against one revision cannot both land (the unique index, as
    `forging`'s review I10)
  - `summaries` lists a proposal with "3 waiting" counts
- `test_models.py` argues the new tables.

### Task 2a.2: The use cases

**Files:** `services/forge/proposals.py`, `tests/forge/test_proposal_use_cases.py`.

Each use case loads under the lock, calls one `Proposal` method, saves, and returns the view:
- `open_import(source, path, by)`: refuses pegi3s with `MF0533`, as `forging.start` does.
- `open_recreate(contract_id, by)` and `open_update(open: Open, by="forge")`: seed each
  module's draft from the registry's contract (`items_of`) as `registry` proposals.
- `change(id, module, command)`: a person's value passes `validate_value` and `check_items`
  first (from `forging._check_person_value`, minus questions).
- `drafted`, `accept_unchanged`, `close`, `rebase`.
- `assemble(id)`:
  - validates each module's values, writes one draft layer for every module under
    `forge_cache/drafts/<id>`, and proves it over the registry and the drafts of
    `depends_on`
  - calls `Proposal.assembled` with the normalised digest, or the problems
  - re-opens the blamed piece on a failure the draft is to blame for
- `registry_values(contract_id) -> dict` for `accept_unchanged`.

Tests:
- an import opens with empty drafts
- an update opens seeded from the registry with every item `proposed` as the registry's
- a person's bad value is refused with its code
- assembling on undecided values writes the layer and records the digest
- a failed proof records `failure` and re-opens the blamed piece
- `test_the_digest_ignores_only_provenance`

### Task 2a.3: Routes

**Files:** `routes/forge_proposals.py` (prefix `/forge/proposals`), `main.py`,
`tests/forge/test_proposal_routes.py`, and `make client`.

| Verb | Path | Does |
|---|---|---|
| `GET` | `` | summaries by state, for the dashboard |
| `POST` | `` | `{source, path}` or `{recreate}` opens |
| `GET` | `/{id}` | the proposal: modules, items with revisions, events, `ready()`, the upstream diff (`ModuleHistory`) for an update |
| `POST` | `/{id}/items` | a person's decision (`module`, `command`) |
| `POST` | `/{id}/accept-unchanged` | |
| `POST` | `/{id}/assemble` | |
| `POST` | `/{id}/close` | |

Refusals map through `REFUSES`. Tests cover each route's happy path and one refusal.

### Task 2a.4: The cut-over

- Tests and publishing re-keyed to proposals: `forge_tests` and `forge_publish` take a proposal
  id. A test run records the normalised digest and calls `Proposal.tested`. Publishing calls
  `published` and stamps the approver. The pull request poll calls `merged`.
- A migration converts each adaptation into a proposal:
  - `reason=import`, or `recreate` when it has `reforge`; its one module is its path.
  - Revisions and items are copied with `module`; `questions:` items are dropped.
  - Phases map: `merged` → `merged`, `in_review` → `in_review`, abandoned → `closed`,
    everything else → `reviewing`.
  - Reviews and steps become events, and test runs and pull requests point at the proposal.
  - Then the old tables are dropped.
- Deleted:
  - `services/forging.py`, `forging_ai.py`, `forge_review.py`, `forge_constructors.py`,
    `forge_rule_preview.py`, `forge/replies.py`
  - the adaptation routes, `mendel_forge/forging/model.py`, `rules.py` and `protocol.py`,
    with their tests
  - the AI worker's forge jobs (drafting returns in slice 3)
- `validate`, `assemble`, `checks`, `values` and `context` move into `proposals/` and take a
  `ContractDraft`. `forge_checks` and `forge_context` follow, for slice 3's tools.
- The old frontend forge pages are left calling removed routes until 2b. **2a and 2b land
  together**, so this is only on the branch; `npx tsc -b` may fail between them, and that is
  ledgered.
- `make check`, `make guards`, and the architecture model regenerated.

## Slice 2b: the screen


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

### Slices 2a–4 (2026-12-10/11)

Built as planned, with these changes recorded in `.superpowers/sdd/2026-12-10-forge-proposals/progress.md`:
- The adaptation chat, its step log and AI review comments are dropped at the migration; revisions are kept.
- A pull request closed without merging has its own move (`unpublished`).
- With the forge off, its routes and MCP tools refuse (`MF0537`) instead of being unregistered,
  and none of its background work, the nightly catalogue sync included, is scheduled.
- Found on the walk and fixed:
  - the update policy rebased an open import into an update; only updates move forward now
  - values that differed only in key order read as changed
  - the chat sat under the proposal

Walk (dev stack, forge on, 1440×900 and 1280×800):
- your 5 adaptations converted into proposals
- the dashboard lists them under *Needs you*
- the star re-draft shows its contract against registry v0.8.0, with the old values struck through
- Assemble ran and recorded a real refusal (`MD0308`, a rule of v0.8.0 the old draft breaks)
- the chat sits beside the proposal
- Settings → Forge shows its four settings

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
