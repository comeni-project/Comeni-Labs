# The forge as proposals: design (step 4)

Step 4 of [the forge and agent rework](2026-12-08-forge-and-agent-rework-design.md). It builds on
[step 2's agent and chat](2026-12-08-agent-and-chat-design.md) and on
[step 3's audit of update bots](2026-12-09-forge-update-bots-audit.md), whose findings and
operator answers this design takes as given.

## Intent

The operator dislikes the forge and doesn't use it. Importing a tool by hand with a command-line
agent is easier. What they want is: **ask for the import, the import is done, and all they do is
accept or change its choices, with the code in view.** Updates should work the way Renovate and
Dependabot do: the forge notices that upstream changed, drafts and tests the update, and it waits
in a queue for review. A chat sits beside every proposal for changes and explanations.

They also asked for code that lasts. Today, three things each partly own "where a forging is":
the fixed step sequence (`mendel_forge/forging/protocol.py`), the 874-line
`services/forging.py`, and a separate AI layer (`services/forging_ai.py`, about 450 lines). The
operator chose to rework the forge around one object that owns its own life. The AI uses that
object's interface, the same interface a person's buttons and other agents (over MCP) use.

## Goals

1. **One `Proposal` object per change to the registry, grouped by tool** (one proposal carries
   every module of a tool that changed, such as all of samtools' modules), owning its reason, its draft contract,
   its tests, its pull request and its state. Only its own methods move it.
2. **The forge's home is a dashboard** of proposals by status. Opening one shows what changed
   upstream, what that does to the contract, its tests and its pull request, with the chat
   beside it.
3. **Imports finish on their own.** Asking for one (from the catalogue, or `/import` in the chat)
   opens a proposal that the agent drafts in full. You arrive to choices waiting.
4. **Updates are found, drafted and tested on their own**, within the limits below. Nothing is
   merged without a person.
5. **The forge agent is step 2's core with a forge description**: a prompt, forge tools and its
   own AI point. It is the same chat component, with the same streaming, cards, *Ask first* and
   compaction.
6. **Every forge tool is also served over MCP**, the way the builder's tools are
   (`mendel_api/agent/mcp.py`). An outside agent can drive a proposal and is recorded as the model.
7. **The forge is off unless switched on** when Comeni starts.

## Non-goals

- #524 (file readers and measurers merged into one measuring piece). That's step 5, on top of
  this design.
- New catalogue sources. nf-core and pegi3s stay the two.
- Merging, releasing or publishing without a person.
- A hosted bot. Background work happens only while this Comeni runs with the forge on.
- Changing the registry's file formats or the contract schema.

## Anti-goals

- **A second agent stack.** The forge uses step 2's core, chat and record; no forge-only loop,
  chat or event stream.
- **AI that only a model can drive.** Every agent action is a `Proposal` method a person can
  also call, recorded the same way apart from who did it.
- **Hidden AI choices.** Each item the agent sets stays a proposal, marked as the AI's with its
  reason, until a person accepts or changes it. Items equal to the registry's current value are
  folded as *unchanged*, and one click (*Accept all unchanged*) accepts them; that click is the
  person's. Nothing is decided by the system.
- **A forge running when it's off.** No routes, no jobs, no network calls to nf-core.

## Constraints

From CLAUDE.md and the invariants:

- `mendel-forge` stays pure except for its source, runner and publisher adapters, which already
  sit behind interfaces. The domain takes the time as an input; it never reads the clock.
- Registry changes need human approval. A proposal ends at an open pull request; merging is a
  person's verb, as today (`merge_forge_tool` takes `by`).
- Model calls go through a declared AI point and typed payload: a new `forge_agent` door in
  `comeni-core` egress, with the guards' field lists pinned.
- Append-only history: an item's revisions are never overwritten (today's `forging/model.py`
  rule, kept).
- A contract's declared ports must agree with readable module source. The validation in
  `forging/validate.py` stays the judge of that.
- Vocabularies and states are closed.

## Approaches considered

- **Keep the adaptation records, replace the driver and the screen.** It changes the least, but
  the records stay shaped by the step sequence (phases, pieces in a fixed order).
- **Keep the step sequence and put the agent and screen on top.** It leaves two ideas of where
  things stand (the phase and the agent's turn), and fights "the import is done when you arrive".
- **Rebuild the domain around a `Proposal` object, with interfaces to the outside (chosen).** The
  object owns its life; sources, tests, publishing and storage are interfaces with one class per
  kind; the decisions are pure. The operator picked it as the design that lasts: "better than
  sequenced ownage pipeline, gives us cleaner code".

## Design

### The domain (`packages/mendel-forge/src/mendel_forge/proposals/`)

Pure, no database and no network. The existing `forging/` package is replaced by it, keeping
what works.

**`Proposal`**, the root object:

- `id`, `tool`, `modules` (each a source and path; one or more), `reason`, `state`, `drafts`
  (one `ContractDraft` per module, since each module has its own contract and registry files;
  item keys are per module), `tests`, `pull_request`, `depends_on` (other open proposals whose drafts its assembly reads, as
  `forge_adaptation.depends_on` does today), `opened_by`, `opened_at`.
- `reason` is closed: `Import`, `Update(held_commit, upstream_commit)` or `Recreate` (from scratch,
  ignoring the registry's current contract). An update starts from the registry's contract,
  seeded as the registry's proposals; the agent revises only the items the upstream change
  affects.
- `state` is closed: `drafting` (the agent is working: proposing, assembling, testing),
  `reviewing` (waiting on a person), `in_review` (pull request open), `merged` and `closed`.
  The legal moves are a plain table inside `Proposal` (state × method), tested as a whole.
  **Failure is not a state:** a failed assemble or test run is recorded on the proposal with its
  reason, and the proposal goes to `reviewing`, where the person retries or asks in the chat.
  Tests are not a state either: their latest result is part of the proposal. An invalid move
  raises a typed refusal carrying a diagnostic code.
- **What needs what:** `assemble` and `test` need every item to *have* a value and validation to
  pass; they run on the AI's proposed values, so an update arrives drafted *and* tested (the
  operator's answer). `publish` needs every item *decided* by a person and passing tests **for
  the current assembly**: a test run records the digest of the draft it ran (as `ForgeTestRun`
  does today), so any change makes it stale. A person's change in `reviewing` re-assembles and
  re-tests by itself.
- **Dependent items re-open.** Pieces stay as item *kinds* with today's declared dependency graph
  (`forging/rules.py`'s `DEPENDS`): changing a contract port re-opens the decided parameters,
  rules, tests and measurers that depend on it. Only the fixed *order* goes.
- **A newer upstream change moves the same proposal forward** (`rebase(upstream_commit)`), as
  Renovate rebases its pull request: items the new change touches re-open, every other decision
  stands. A proposal in `in_review` goes back to `reviewing`.
- **A change after the pull request is open** moves the proposal back to `reviewing`; the next
  `publish` re-assembles, re-tests and pushes to the same branch. `merged` is set by the person's
  `merge` verb, or by the pull request poll seeing it merged on GitHub (today's `poll()`).
- Methods, each the only way to make its change:
  - `propose(item, value, reason, by)`: the AI's or the registry's value; it waits for a person.
  - `accept(item, by)`, `change(item, value, by)`, `reject(item, by)`: a person's decision.
  - `accept_unchanged(by)`: a person accepts every item still equal to the registry's value.
  - `assemble() -> Assembly`: validation, then the draft layer's files. Refused while an item is
    unresolved or validation fails; a failure names the item it blames.
  - `test(runner)`, `record_results(...)`, `publish(publisher, by)`, `close(why, by)`,
    `rebase(upstream_commit)`.
- **Three records, one job each.** Item revisions hold what was proposed and decided per item.
  Proposal events hold only the proposal's life (`Opened`, `Assembled`, `Tested`, `Published`,
  `Rebased`, `Closed`, …), a closed set the methods return and the store appends. The
  conversation's events refer to these and never copy them.

**`ContractDraft`**, a value object: the items, each with its append-only revisions (who, move,
value, reason). Today's `Actor` (`ai`, `person`, `registry`) and `Move` vocabularies carry over.
**The fixed piece order goes**: any item can be proposed or decided at any time, and `assemble`
is what checks the whole. The `questions` piece goes too; questions are asked in the chat.

**`UpdatePolicy`**, a pure function:

```
decide(held, upstream, settings, open_proposals, now) -> list[Open | Rebase]
```

- `held`: what the registry has (module, upstream commit, tool version), from `state.held`.
- `upstream`: each module's latest commit and when it landed, from the source snapshot.
- `settings`: cooldown (3 days), limit (3 in progress), ignored and pinned modules.
- Any upstream change to a held module counts, even with the same tool version (the operator's
  answer). A change younger than the cooldown waits. A pinned module is proposed only up to its
  pin; an ignored one never.
- Groups changed modules by tool: one `Open` per tool, counting once against the limit. A newer
  change to a tool with an open update returns `Rebase` for it. Ignore and pin are per tool.
- `held` needs each module's commit, which the registry records (`Upstream.sha`) and
  `state.Held` doesn't carry yet.
- Opens at most `limit - in_progress` updates, oldest change first, sorted so the same inputs give
  the same list.

**Kept as they are, re-homed under `proposals/`:** `validate.py`, `assemble.py`, `checks.py`,
`values.py`, `rules.py`'s value rules (minus piece gating), `testing.py`, `publishing.py`'s
placement. **Removed:** `forging/protocol.py` and the `comeni-flow` declaration for forging.

### The interfaces (`mendel_forge`)

- **`ModuleHistory`** (new, beside `CatalogueSource`): `files_at(module, commit) -> ModuleFiles`
  and `diff(module, from_commit, to_commit) -> ModuleDiff` (unified diff per file, the commit list
  with messages, the tool version at each end). nf-core implements it with git (its clone is
  already blobless with full history). A source without history, such as pegi3s, declares so,
  and its proposals show files without a diff.
- **`TestRunner`** stays. **`RegistryPublisher`** stays and gains
  `update_pull_request(number, change)`, which pushes a new commit to the proposal's branch.
- **`ProposalStore`** (new): `load(id) -> Proposal`, `save(proposal, events)`,
  `open_proposals() -> list[Summary]`, `lock(id)`. Only the API's Postgres implementation
  touches tables.

### The application (`packages/mendel-api`)

- **`services/forge/`** replaces `forging.py`, `forging_ai.py` and the `forge_*.py` services with
  thin use cases: `open_import`, `open_recreate`, `run_policy`, `decide_item`, `assemble`,
  `test`, `publish`, `close`. Each one loads, calls a `Proposal` method, saves, and enqueues any
  job. No rules live here.
- **Tables:** `forge_proposal` (root, reason, state), `forge_item` and `forge_revision` (the draft,
  shaped as today), `forge_proposal_event` (history), and the existing test run and pull request
  tables re-keyed to proposals. A migration converts open and finished adaptations into
  proposals (`reason=Import`, or `Recreate` for a re-forge), each with one module, keeping every
  revision and `depends_on`. Abandoned ones become `closed`. `forge_review` rows (the old AI
  review comments) become history events on their proposal, and the table goes.
- **Settings** gain `forge_cooldown_days` (3), `forge_limit` (3) and `forge_ignored` /
  `forge_pinned` (per tool, installation-only, as the operator chose), edited on the Settings
  page.

### The forge agent

- `mendel_api/agent/forge.py`: an `AgentDescription` like `BUILDER`, with prompt `forge.agent.v1`,
  the `forge_agent` door, a new model purpose `forge`, and a conversation per proposal.
- **A conversation is its own record, run by one generic service.** See slice 0: the forge
  implements the conversation's `Subject` interface for a proposal.
- **Tools**, each a thin call to a use case. Writes are marked so *Ask first* applies:
  - reads: `read_upstream(at)`, `read_diff`, `read_contract` (the registry's current one),
    `read_draft`, `read_tests`, `read_checks` (validation results), returning compact views
  - writes: `propose_items` (a batch, so a piece is one step, not one step per item),
    `assemble`, `run_tests`
  - person-only, never given to the model or served over MCP: `accept`, `change`, `reject`,
    `publish`, `close`, `merge`. The model reads untrusted upstream text, so it never pushes
    to GitHub.
- **Token budget.** The opening message carries the upstream diff (or the module's files), so the
  first turn doesn't spend steps reading it. The plan sets a budget for one import and one update
  of a known module, checked against recorded turns.
- **Drafting is a turn the system starts.** Opening a proposal starts an agent turn with a fixed
  opening message ("Draft this import" or "Draft this update from X to Y"). It drafts everything,
  assembles, runs the tests, and ends with a summary of what needs you.
- **Ask first applies to turns a person starts.** A system turn runs as *review after*: its writes
  are proposals that wait for a person anyway, so holding them would only stop the import being
  done when you arrive.
- **MCP:** every forge tool is served on the existing MCP server next to the builder's, with an
  `open_proposal` entry tool like `open_draft`. Person-only tools aren't served.
- A failed tool, a refused assemble or failed tests come back to the agent as typed results it can
  act on, within step 2's step limit.

### Background work

- An arq cron runs `run_policy` at startup and daily: sync the sources (today's job), run
  `UpdatePolicy`, open what it returns, and start a drafting turn for each.
- Drafting turns go through the existing job queue, so the limit also bounds model and test spend.
- **New imports are only opened by a person**, never by the policy.

### Turning the forge on

- `COMENI_FORGE=on` in `.env`, or `make dev FORGE=on`, read once at startup. The default is off.
- **Off:** the forge's routers, cron jobs and MCP tools aren't registered (the `forge_agent`
  door stays declared, since the egress guards list doors statically; nothing calls it);
  the frontend hides the Forge tab (the session view says whether the forge is on). The forge's
  tables remain, so switching it on again finds everything.
- `docker-compose.yml` keeps the forge's cache mount (it costs nothing). The GitHub token and
  Wiener URL are only read when on.

### The screen (`frontend/src/forge/`, rewritten)

- **`/forge`, the dashboard:** tabs for *Needs you*, *Working*, *In review*, *Merged, next
  release*, *Ignored* and *Held* (waiting out the cooldown or the limit). *Ignored* and *Held* are
  computed live from the settings and `UpdatePolicy`, not stored. A row shows the module, the reason ("fastp 0.23 → 0.24", "import quast"), the state, the
  tests' result, and "4 choices waiting". There's a button to browse the catalogue. The
  catalogue page stays for browsing and importing.
- **`/forge/:id`, a proposal:** a column with three sections, the chat beside it.
  1. **Upstream:** the tool version, the commit list and the module's diff (`main.nf`, `meta.yml`),
     using step 2's `FileDiff`. For an import: the module's files.
  2. **Contract:** the YAML the forge will write, as a diff against the registry's current
     contract (or whole, for an import). Each AI choice is marked inline with its reason and
     *Accept* / *Change*; unchanged items are folded. An *Accept all unchanged* button.
  3. **Tests and pull request:** cases, results and the pull request's state, with *Publish*,
     *Merge* and *Close* as the person's verbs.
- **Chat:** step 2's `Chat`, `Input`, `ActionArea` and `Queue`, pointed at the proposal's
  conversation, with `/import <module>`, `/ignore`, `/pin` and `/recreate` in the `/` menu, and
  `@` for items.
- Removed: `ToolPage`, `TestsPage`, `PublishPage`, `ItemConstructor`, `Inspector`, `Assistant`,
  `QuestionAnswer`, `useForgeSteps`, `stages.ts` and the old `Composer` (once nothing else uses it).

## The slices

0. **The conversation service (finishes step 2, before its PR).** Step 2's Mendel-side runner
   (`agent/loop.py` and `agent/chat.py`, about 800 lines) does queueing, withdraw, retry,
   compaction, *Ask first* and resume, keyed on build sessions and mixed with builder-only work.
   Split it into:
   - an `agent_conversation` record that owns `agent_event` and the turn rows; a build session
     (and later a proposal) holds a conversation id; the stream, stop key and withdraw lock key
     on the conversation
   - a generic conversation service for everything above
   - a `Subject` interface each agent's subject implements: snapshot and changes since a turn
     (the "what changed" card), restore (revoke), rebuild after a failed turn, and what `@` can
     mention. The builder's draft is the first implementation.

   The builder's chat is walked again in the browser. About 3–4 days; the operator chose to do it
   now so step 2 lands in the shape the forge needs.
1. **Domain and store.** `Proposal`, `ContractDraft`, `UpdatePolicy`, `ModuleHistory`,
   `ProposalStore`, the tables and migration, and the use cases. The old forge pages may break on
   the branch between slices; everything lands as one PR, so no adapters are built for pages slice
   2 deletes.
2. **The screen.** The dashboard and the proposal page with the upstream and contract diffs and
   *Accept* / *Change*. The old forge pages go.
3. **The agent.** The forge description, its `Subject`, tools, door, prompt, the drafting turn,
   the token budget and MCP; `forging_ai.py`, the protocol and the old chat go.
4. **The background and the switch.** The policy cron, the settings, ignore and pin, and
   `COMENI_FORGE`, with a test that a stack started with the forge off has none of its routes,
   jobs or MCP tools.

Each slice ends with its tests, `make check`, `make guards` and a browser walk. A slice that needs
a real model walks with stand-in turns until the operator's limit allows a live one.

## Builder check answers

A fresh reviewer read this design as its builder. Its questions, and how each was settled:

1. *Can tests run while choices wait?* Yes: assembling and testing need values, publishing needs
   decisions (the operator's "drafted and tested" answer). Written into the `Proposal` section.
2. *Where does a forge conversation live?* In a new `agent_conversation` record (my call: the
   lasting shape, and cheap while step 2 is unmerged).
3. *Does Ask first hold a system turn?* No (my call; its writes are proposals anyway).
4. *Grouping:* one proposal per tool (the operator's answer, 2026-12-10). Ignoring a single
   version is left out; pin and ignore cover it (my call).
5. *Changes after the pull request:* back to `reviewing`, then re-publish to the same branch;
   `merged` from the verb or the poll (my call, following the audit's "amend").
6. *Unchanged items:* folded and accepted by one person's click, not by the system (my call:
   keeps "only a person decides").
7. *Dependencies and old reviews:* `depends_on` kept; old reviews become history events (my call).

## Audit (2026-12-10)

After approval, the operator asked for an audit of long-term upkeep, correctness and design. It
was checked against the code, and the design above now includes each fix:

- **Correctness:** one draft per module under a tool's proposal; dependent items re-open (the
  dependency graph stays, only the order goes); tests belong to one assembly's digest; a newer
  upstream change rebases the same proposal instead of discarding the person's review; failure
  is recorded, not a dead-end state; `Held` gains the module's commit.
- **Safety:** publishing is person-only, since the model reads untrusted upstream text.
  Automatic drafting runs upstream containers through Wiener without a click; the operator
  accepted that, with the 3-day cooldown as the safeguard.
- **Upkeep:** step 2's runner is split into a generic conversation service plus a `Subject`
  interface (slice 0, before step 2's PR, the operator's choice); each history record has one job;
  batch tools, a pre-loaded opening message and update-only-what-changed keep tokens down, with
  a budget as a test; no throwaway adapters between slices; the door stays declared when the
  forge is off; module history is its own interface; the proposal's states are a table inside it.

## Left to the builder

- File and class names inside the packages named above.
- How events are named, as long as the set is closed and covers every method.
- The dashboard's empty states and copy, in the existing tokens and components.
- Whether `ContractDraft` is a Pydantic model or a frozen dataclass, following `forging/model.py`.
