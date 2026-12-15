# Audit: Obsidian Copilot's agent and chat, against Comeni

Step 1 of [the forge and agent rework](2026-12-08-forge-and-agent-rework-design.md). It maps what
Copilot for Obsidian does, how it builds it, what Comeni has today, and whether Comeni should
**adopt**, **adapt** or **skip** each feature. The operator's picks become step 2's scope.

- **Source:** `logancyang/obsidian-copilot`, commit `11f50263c3955402dbfd898890b3c9dddb11b71a`
  (2026-12-08), read from a scratch clone outside this repository.
- **Licence:** AGPL-3.0. Comeni is Apache-2.0. **Ideas, not code:** this page describes behaviour
  and structure in prose. No source, prompt text or assets were copied, and none may be when
  building from it. Paths into their repository are cited so a reader can check a claim.
- **Method:**
  - their behaviour inventory (`internal-docs/feature-map/`, one file per part of the screen) and
    user docs (`docs/agent-mode-and-tools.md`, `docs/context-and-mentions.md`)
  - every screenshot in the repository and the docs
  - the components and stories behind each part of the screen (`apps/obsidian/src/agentMode/ui/`,
    153 stories)
  - the agent code (`apps/obsidian/src/agentMode/`)

  Their component gallery was not built: it runs inside an Obsidian vault and needs `npm install`
  on the whole repository. Comeni's chat was read in code, not on screen, because the dev stack's
  database was down. Both are noted where they limit a claim.
- Sizes are rough: **S** about a day, **M** a few days, **L** a week or more.

## What matters most

1. **Copilot's agent is not Copilot's.** Since V4 it is a client for other agents: OpenCode,
   Claude Code and Codex. It drives them over the Agent Client Protocol (ACP, a JSON-RPC protocol
   over a subprocess) or, for Claude, through the Claude Agent SDK in-process
   (`agentMode/acp/`, `agentMode/sdk/`). The loop, the tool calling, prompt caching and compaction
   are the backend's. Copilot's value is the **screen around the agent**, plus its own tools,
   which it offers to whichever agent runs through a local MCP server (`session/copilotMcpServer.ts`).
   Much of its token efficiency is the backends', not something Copilot implements.
2. **Comeni's agent code is organized worse than Copilot's** (section h). Copilot is built to work
   with any agent: a conversation layer that doesn't know which agent runs, one adapter per kind of
   agent, a descriptor and a registry, typed events the screen reads, and features that plug in
   their own state and cards without touching the core. Comeni's loop is a single builder-specific
   procedure. It mixes provider message shapes, database writes, screen blocks and tool dispatch,
   and special-cases tools by name. It cannot serve the forge or any other agent without being
   copied. Comeni does serve its tools to outside agents over MCP (`mendel_api/agent/mcp.py`),
   which is why "a CLI agent imports faster" works today.
3. **Comeni has two agent experiences, not one.** The builder is a real tool-using agent with a
   chat (`frontend/src/build/living/`: `AgentThread`, `ToolTrail`, `AgentQuestion`, `Composer`).
   The forge is not. Its AI makes one validated drafting call per piece
   (`mendel_api/services/forging_ai.py`), and its chat is a separate component
   (`frontend/src/forge/Assistant.tsx`). If step 2 improves one shared loop and one shared chat,
   step 4's forge gets them without building them again.
4. **The screen is worth copying, and copying it costs no code.** Its look comes from restraint on
   the host's theme colours, which map onto Comeni's tokens. The parts that make it good are the
   folded activity lines, one card anatomy, cards pinned above the input, and an input that
   teaches its own shortcuts ("The screen, part by part").
5. **The review of AI edits is what to take most.** Copilot shows each turn's file changes as a
   diff, with the option to undo one change or all of them, and blocks an undo when the file
   changed since. That is the operator's "I accept choices and see the code". It also maps onto
   the forge's planned proposals queue.

## The screen, part by part

This section is about the look and how it behaves, which the operator wants for Comeni's chats.
The screenshots are `images/copilot-v4-agent-mode.png` (the current V4 chat beside a note) and
the V4 teammate screenshots linked from `docs/copilot-teammates.md`. The repository's other
images (`images/Agent-Mode.png`, `Add-Context.png`, `Prompt-Palette.png` and others) show the
older V3 chat. They are useful for the input and the `@` menu, but the layout has moved on since.

### The look comes from restraint, not from a palette

Copilot has no colours of its own. Every colour in its Tailwind configuration is an Obsidian
theme variable (`tailwind.config.js`): normal and muted text, accent, primary and secondary
background, hover, error. The look is made by:
- *Two text sizes:* small for content and labels, extra-small and muted for anything secondary.
- *One card shape:* a rounded box on the secondary background with a hairline border.
- *Hairline dividers:* inside a card, between header, body and actions.
- *Little else:* almost no icons beyond one small one per row, and colour only where it means
  something.

The agent's reply has no bubble at all: it reads as plain text on the page. Only the person's
message sits in a box, full width, so the eye goes to the reply.

**For Comeni:** this carries over onto our tokens without copying anything. Copilot's two
backgrounds are our `--paper` and `--canvas`, its border is `--line`, its text is `--ink`, and
its hover is `--hover`. We have meanings it lacks, `--ai`, `--needs-you` and `--done`, and they
should keep their current jobs. Our chat already uses `--ai` for the AI badge
(`frontend/src/build/living/AgentThread.tsx`). Our person bubble sits on the right, at 85% width,
on `--now-soft`, the way a messaging app does it. Copilot's full-width box with plain reply text
is calmer, and better suited to a working tool.

### A reply

From the V4 screenshot, a turn reads top to bottom:
1. The person's message, in its box.
2. One muted line with a stack icon, such as "Read 12 files, ran 2 commands, thought for 14s",
   with a chevron to open it.
3. The agent's text.
4. A second line, "Edited 6 files", with its own chevron.
5. More text. Links to notes are in the accent colour.
6. A muted footer, "Worked for 1m 12s", with copy and insert icons at the right.

How it is built (`ui/agentTrail.ts`, `ui/activityGroups.ts`):
- *A reply is a list of parts:* text, thought, tool call, plan and compaction.
- *Runs of steps fold.* Consecutive tool calls and thoughts fold into one activity group, broken
  only by text.
- *The summary line counts by family:* commands run, files read, files edited, searches, and
  thinking time. It counts distinct files, skips a failed edit (the note did not change), and
  reports how many steps failed.
- *A tool can claim its own card.* A card kind decides whether it takes a call and renders it.
  Edits become the "Edited N files" line; a saved memory becomes a "remembered" card. The core
  never names a tool.
- *Thinking folds the same way:* it shows while it runs, then becomes "Thought for 14s"
  (`ui/ReasoningBlock.tsx`).

**Comeni today** (`ToolTrail.tsx`):
- *While working:* each step is listed live, with a pulsing dot and *Thinking…*.
- *Once answered:* the steps fold into "How I got here · N steps".

That is the same idea, with two gaps:
- The folded line only counts steps. It doesn't say what they were ("read 3 contracts, changed 2
  settings").
- There is one fold for the whole turn, placed before the answer, instead of a fold per run of
  steps between pieces of text. The agent's narration between rounds of tools is hidden in the
  fold rather than read in place.

**Copy:**
- the per-run fold
- the family summary, in Comeni's words (looked at the pipeline, read 3 contracts, chose a tool,
  set 2 values)
- thinking time
- the "Worked for" footer
- card kinds per tool

Our own cards (a suggested command, a question, the hand-over) become card kinds.

### Cards that wait for the person

The permission, question and plan cards have the same anatomy:
- *Header:* a small accent icon and a title ("Permission required", "Question for you", "Plan
  proposed"). A plan's header also carries a status chip: Pending, Approved, Rejected or
  Feedback sent.
- *Body:* who wants what, in a sentence. The proposed change shows as a diff, or the raw input
  sits behind *Show details*.
- *Footer:* actions on the right. The safe choice is the highlighted one; an "always" choice
  explains on hover what it covers.
- *A plan's card also has a feedback box*, so the person can redirect it instead of only
  approving or rejecting.

(`ui/ToolPermissionCard.tsx`, `ui/AskUserQuestionCard.tsx`, `ui/PlanProposalCard.tsx`.)

**Where they sit is the clever part.** Cards waiting for an answer sit in an action area pinned
above the message box. They stay there until answered, even while the reply keeps streaming
above (`docs/agent-mode-and-tools.md`, "Models, effort, and permissions"). The person never has
to scroll to find what is waiting for them. When several questions come together they become
tabs, and picking an answer to a pick-one question moves to the next.

**Comeni today:**
- *Questions* (`AgentQuestion.tsx`): a bordered box with the question in bold and options as
  buttons, sitting inside the turn.
- *Suggested commands* (`CommandCard` in `AgentThread.tsx`): a card with an AI badge.
- *Answering:* only the newest question can be answered. Once the person says anything else, the
  agent asks again if it still needs to.

**Copy:**
- the one card anatomy for every card
- the pinned action area above the input
- tabs for several questions
- the plan card with its feedback box (for the forge's import)

### What a turn changed

The "Files changed" card ends a turn that edited notes (`ui/FilesChangedCard.tsx`):
- *Header:* a small diff icon, the count, and total lines added and removed.
- *Rows:* one per file, with the name, a "new" or "deleted" badge, the counts, and the folder in
  muted text below.
- *Length:* it scrolls after about ten files.

Choosing a row opens the diff in a tab (`ui/renderedDiff/`). This is the part to study most:
- *It is a rendered diff, not a code diff.* The note reads as it normally does: removed words
  struck through, added words highlighted, unchanged text as usual. The diff works at word level
  inside aligned blocks, and has its own handling for tables (`tokenDiff.ts`, `alignBlocks.ts`,
  `tableDiff.ts`). Files that aren't notes fall back to a plain line diff.
- *A strip along the edge stands for the whole file*, with one mark per change: green for added,
  red for removed, blue for both. Marks a line apart merge into one.
- *"1 of 6" with up and down arrows* steps through the changes. A jump lands the change in the
  upper third and flashes it once (`ChangeScroller.tsx`).
- *Revoke undoes one stretch, and Revoke all undoes the turn.* A stretch is only undone if its
  lines are still there, unchanged and in order, exactly once (`revokeRun.ts`). If someone edited
  them since, the undo is refused with the reason.
- *Selecting text in the diff attaches it to the next message*, with its marks kept. So "why did
  you change this?" is about exactly that change.

**Comeni today:** nothing like it. The pipeline file view (`PipelineFile.tsx`, `fileLines.ts`)
shows the file with each line opening its reason, but not what a turn changed. The forge shows
proposals as items, never the contract YAML or the module's code.

**Copy, all of it,** adapted to YAML and Nextflow:
- *The changed-files card* for `pipeline.yml` (builder), and for the contract YAML and
  `main.nf` (forge).
- *A rendered diff by value.* Each changed setting shows as old struck through and new
  highlighted, with the AI's mark and its reason beside it.
- *The change strip and the stepper.*
- *Revoke through Comeni's change writer:* recorded as the person's change, refused when the
  value changed since.
- *Diff selection into the chat.*

This is the operator's "I accept choices and see the code".

### The input

From the V4 screenshots (`images/copilot-v4-agent-mode.png`, the teammates start screen):
- *The box:* one rounded box with the placeholder "Ask anything · @ to add context · / for
  commands". The placeholder teaches both shortcuts.
- *Its bottom row,* left to right:
  - `+` to add context
  - the model and effort, such as "Opus 5 · high", with a chevron
  - a space
  - the mode, coloured by risk: muted for Safe, blue for Plan, red for Auto
    (`components/ui/ModePicker.tsx`)
  - a round send button that turns into Stop while the agent works and the box is empty
- *Above the box, a quiet row of icons at the right:*
  - the context ring (`ui/AgentContextMeter.tsx`): an outline circle that fills up and warns at
    85%; hovering shows "used / window (percent)" and a bar
  - new chat
  - history
  - more actions

  While tasks run, the row starts with "N tasks running".
- *The mode menu:* each mode has its name and a one-line description.
- *The `@` menu* (V3 screenshot `Add-Context.png`, same behaviour in V4): it lists matches with
  title and path. Hovering one previews its content above.
- *Attachments:* each becomes a badge above the text. The open note is a "current" badge you can
  remove, and a selection shows its line numbers ("L5-6").

**Comeni today** (`Composer.tsx`): a rounded box with a text area and a send icon. It has no
`+`, no model, no mode, no meter, no shortcuts and no badges.

**Copy:**
- the whole input layout, with our model per purpose in the model slot
- the mode slot, if the operator wants modes
- the context ring
- `@` and `/` with their menus
- badges for what is attached
- send turning into stop

### Queued messages

Messages sent while the agent works wait above the input under "Sends when the agent finishes"
(or "reads these at its next step", for agents that take them mid-turn). Each has *withdraw*
(back into the box) and *remove*, and the group has *send now* (`ui/QueuedMessageList.tsx`).
Stopping a reply returns waiting messages to the box, with their attachments.

**Comeni today:** messages queue and run in order, and a sent message shows faded until it lands
(`AgentThread.tsx`, `sending`). They can't be withdrawn.

**Copy:** the waiting list above the input, with withdraw and send now.

### Status and failure

- *Every failure is a card with one way forward:* install, update, sign in, reload, retry
  (`ui/AgentStatusCard.tsx`, `feature-map/status-and-error-cards.md`).
- *A reply that stopped early says why:* the output limit, the step limit, or a refusal. On an
  output limit, Copilot asks the agent once to continue in smaller steps. A turn that ended
  silently is flagged, so the chat never looks frozen (`ui/AgentTrailView.tsx`).

**Comeni today:**
- *Errors:* a failed turn shows a coded notice with Retry.
- *Limits:* a step limit says "I stopped here".
- *No model:* the notice points to Settings.

**Copy:** one action per failure card (Sign in, Open Settings, Retry), and naming the cause when
a reply stops early.

### The start screen

V4's empty chat is mostly air: a large "Ask me anything." headline, the row of agents to talk to,
the input, and one dismissible card. Below it sits a shelf of Recent chats, Relevant Notes and
Projects.

**Comeni today:** a new analysis opens on Build with the chat beside the canvas. A start state
with suggested first prompts (from the analysis's data, or the forge's "import a module") would
help, but it is not central.

### Chats around the chat

Tabs (one per open chat), a searchable history grouped by date, chats saved as notes,
archive, bookmarks, "continue from here in a new chat". Most of this is Obsidian-shaped. Two
parts carry over:
- **History,** searchable, per analysis.
- **Continue from here**, for trying a different direction without losing the first.

## a. The agent

**Copilot.** A backend-agnostic session layer (`agentMode/session/`) holds the conversation,
message store and saved state. Behind it, one adapter per *kind* of backend: the ACP subprocess
adapter, and the in-process SDK adapter. Each backend is a folder with a descriptor, listed in
one registry (`agentMode/backends/registry.ts`). Adding a backend needs no change to the session
or the UI; if it does, their own notes treat that as a leak (`agentMode/AGENTS.md`). Both adapters
emit the same stream of session events (text, reasoning, tool calls, plan, usage, compaction,
tasks), so the UI never knows which agent runs.

**Comeni today.** One loop for the builder: one job per message, up to a token budget
(`agent_max_tokens`, 200 000), ending when the model replies, asks or reaches a limit. Each tool
call is written to the turn before the next model call; every model call is an `ai_invocation` row.
Transports sit behind `AgentTransport` (`comeni_ai/agent.py`), and a scripted transport replays
tests. The loop is Mendel's, not shared: the forge does not use it.

**Verdict.**
- **Adopt: Copilot's organization** (L, section h). A conversation layer that knows no agent, a
  backend contract, one backend per kind, a descriptor per agent, typed events. Comeni's own loop
  becomes one backend among others.
- **Adapt: any agent as a backend** (L, after the restructure). With the contract in place, an
  outside agent (Claude Code, Codex, OpenCode) is one more backend. Comeni's tools reach it over
  the MCP server it already has, and its writes are recorded as the model's, with the client named.
  Three of Comeni's rules need a decision:
  - *Declared AI points:* an outside agent's own model calls are not Comeni's to declare or
    record. Comeni records only what reaches its tools.
  - *Replays:* they still use recorded decisions, because every change goes through the change
    writer.
  - *Self-hosting:* Comeni's own loop stays the default, so a lab without an outside agent keeps
    the same capability.

  See the questions at the end.

## b. Tools and permissions

**Copilot.** Three modes, picked in the chat input and cycled with a key: *Safe* asks before
acting, *Plan* proposes a plan to approve first, *Auto* acts. A permission card says who wants to
run what, shows the change, and offers allow once, allow always or deny. Tools are grouped into
read-only and write; read-only calls never ask (`feature-map/permission-requests.md`,
`feature-map/plan-proposals.md`). A plan card can be opened read-only, approved, rejected, or sent
back with feedback, and the chat input is dimmed until the person decides.

**Comeni today.** The agent never asks permission: it acts, and every choice it makes is recorded
as tier 4 with its reason and flagged for review, without blocking. The person's direct changes go
through the same writer (`mendel_api/services/changes.py`). The agent asks only when it needs an
answer (`agent/ask.py`).

**Verdict.**
- **Adapt: a mode switch** (S–M). *Review after* (today's behaviour) and *Ask first*, where a
  tool that changes the pipeline waits on a card showing the change. Read-only tools never ask.
  Tier 4 recording stays the same in both modes; *Ask first* only adds a gate before the write.
- **Adapt: plan proposals** (M). For a large request ("import nf-core/quast", "build an RNA-seq
  pipeline"), the agent proposes its steps first, as a card to approve, reject or redirect. This
  fits the forge's import well.

## c. Context

**Copilot.**
- *Mentions:* `@` lists notes, folders and web tabs and attaches them. The open note shows as a
  removable "current" badge; a selection becomes a badge with its line.
- *Quotes from the chat:* selecting text in an earlier reply adds it to the next message as a
  quote, with an optional comment.
- *Commands:* `/` lists `compact`, the agent's skills and saved custom prompts.
- *Projects:* own instructions, linked context and chat history.
- *Sent by reference:* folders are sent as paths, and the agent reads them through its tools. A
  project's context is sent once, then only its updates (`session/promptEnvelope.ts`).

(`feature-map/chat-input.md`, `feature-map/projects.md`.)

**Comeni today.** In the forge, a message sent while a part is selected is about that part
(`Assistant.tsx`). The builder's agent reads the pipeline through tools; the Console carries what
the person saw. There are no mentions, quotes or saved commands.

**Verdict.**
- **Adopt: `@` mentions of Comeni's own things** (M). Steps, settings, samples, contract fields in
  the forge. A mention sends a reference the agent resolves with a tool, never file content, which
  keeps the payload rule (a pipeline never holds a path, sample name or file content).
- **Adopt: quote a reply** (S). Select text in a reply to answer that part.
- **Adopt: `/` commands** (S–M). `/compact`, plus saved prompts such as `/import <module>` for
  the forge, declared alongside the agent's prompt rather than typed freely into it.
- **Skip: projects** for now. An analysis already scopes a conversation in Comeni.

## d. Tokens and cost

**Copilot.**
- *The meter:* `Usage` shows how full the context window is, from the backend's reported usage
  and the model's window size. Where the agent's plan reports it, it also shows the plan's usage
  (`session/UsageTracker.ts`, `ui/AgentContextMeter.tsx`).
- *Compaction:* it happens on request (`/compact`) or automatically when the context fills. The
  chat shows it with the token count before and after (`feature-map/replies.md`). The backend does
  the summarising.

**Comeni today.**
- *Recorded:* every model call's input, output and cached tokens go on its `ai_invocation`
  (`agent/loop.py`). The builder's header and the forge's chat show a session's tokens.
- *Trimmed:* history is the last `agent_history_turns` turns (20), and older turns are dropped
  with a marker (#558), not summarised.
- *Limited:* a turn stops at `agent_max_tokens`.

**Verdict.**
- **Adopt: a context meter** (S). How full the window is for the next call, beside the tokens
  spent. The numbers are already recorded.
- **Adapt: compaction by summary** (M). Instead of dropping turns past 20, summarise them once and
  keep the summary as a recorded model reply. A replay uses the recorded summary, so the same
  inputs and decisions still reproduce the output. Show it in the chat with before and after
  counts, as Copilot does.
- **Adapt: send context once** (S). Static context (the agent's tool and registry overview, the
  analysis's facts) goes first and unchanged, so provider prompt caching hits. Only what changed
  is repeated. `cached_tokens` is already recorded, so the gain can be measured with
  `tools/measure_prompts.py` (see #599).

## e. Proposed edits and their review

**Copilot.**
- *The list:* each turn that changed files ends with the files, lines added and removed, and new
  or deleted.
- *The diff:* opening one shows struck-through and highlighted text with margin marks, and steps
  change by change.
- *Undo:* `Revoke` undoes one change and `Revoke all` restores the file as it was before the turn.
  Both are refused when the text changed since.
- *Feeding back:* a selection in a diff can be added to the next message
  (`feature-map/turn-diffs.md`, `session/editTargets.ts`).

**Comeni today.** Each AI choice is a tier-4 decision with its reason, reviewable one by one, and
the pipeline file's lines open their reasons (`fileLines`). The forge shows proposals as items to
accept or change. Neither shows the *diff* a turn made to `pipeline.yml`, and the forge never shows
the contract YAML it will write, or the module's code.

**Verdict.**
- **Adopt: a diff per turn** (M). After a turn, list what it changed in `pipeline.yml` (builder)
  or the contract YAML (forge), as a diff. AI choices are marked in it, and each links to its reason.
- **Adapt: undo one change, or the turn** (M). Revoking goes through the same change writer as
  any direct change: recorded as the person's, never a raw file edit. It is refused when the
  same value changed since. This keeps "repair changes the IR and re-emits".
- **Adopt: add a diff selection to the chat** (S).

## f. The chat screen

The detailed walk through each part is in "The screen, part by part" above; this is the summary.

**Copilot.**
- *Replies:* they stream. Reasoning shows while running, then collapses to how long it took. Tool
  calls collapse into one summary line that expands step by step.
- *Turns:* a duration counter, a plan checklist with progress, cards for subagents and
  background tasks, and lazy loading of earlier messages that keeps the view still.
- *Each response:* copy and insert actions, day labels, and "continue from here in a new chat"
  (`feature-map/replies.md`).
- *Queued messages:* withdraw, remove, send now (stopping the current reply), and joined into one
  when the agent finishes (`feature-map/queued-messages.md`).
- *Around the chat:* tabs for several chats, a searchable history, chats saved as notes, and
  error and sign-in cards with one clear action (`feature-map/status-and-error-cards.md`).

**Comeni today.**
- *One stream:* messages queue and run in order, and a complete build ends with a hand-over card.
- *What is shown:* tool lines in `ToolTrail`, question cards in `AgentQuestion`, and model call
  details in `CallPanel`.
- *How it updates:* the page polls every 2 seconds (`useGate.ts`); replies do not stream.
- *Two chats:* the forge's `Assistant` is a separate chat with its own rendering.

**Verdict.**
- **Adopt: one chat component for both** (M). Builder and forge render the same event stream.
  This is the base for everything else in this section.
- **Adopt: a collapsed activity line** (S), "read 3 contracts, changed 2 settings", expandable;
  and a turn duration counter (S).
- **Adopt: queue controls** (S): withdraw and send now.
- **Adapt: streaming** (M). Replace the 2-second poll with a server-sent stream of turn events. It
  is not needed for correctness; it is what makes the chat feel alive.
- **Adopt: chat history** (S–M): earlier conversations of an analysis, searchable.
- **Skip:** tabs, chats saved as notes, insert at cursor. Obsidian-shaped; Comeni's analysis
  page already scopes the chat.

## g. Models and settings

**Copilot.** A model and effort picker per chat, grouped by agent. A default model and effort per
agent. Your own key, a local model, or an existing Claude or ChatGPT sign-in
(`feature-map/agent-setup.md`, `feature-map/chat-input.md`).

**Comeni today.** A model per purpose (`model_access(agent, purpose)`), set in Settings; API key,
local endpoint or the ChatGPT subscription (#457). Nothing is chosen per chat.

**Verdict.**
- **Adapt: model and effort in the chat** (S). Show the purpose's model in the input and let the
  person change it for this conversation. The default stays in Settings.

## h. How the agent code is organized

**Copilot** (`agentMode/AGENTS.md`, `agentMode/session/types.ts`, `agentMode/backends/registry.ts`):
- *A conversation layer that knows no agent.* The session holds messages, saved state and the
  bridge to the screen, and depends on a backend contract only.
- *A backend contract.* Start a session, send a prompt, cancel, set the mode or model, read the
  context window. It also emits one stream of typed session events: text, reasoning, tool call
  started and updated, plan, usage, compaction, task started and ended, turn ended. A
  method a backend lacks raises a declared "unsupported" error rather than being checked by name.
- *One adapter per kind of agent:* a subprocess speaking ACP, and an in-process SDK. Neither imports
  the other.
- *A descriptor per agent, one registry naming them all.* Adding an agent touches its own folder and
  the registry line. A change needed anywhere else counts as a leak in the contract.
- *Features plug in.* A tool that deserves its own card registers a card kind. A feature that keeps
  state on a chat registers an extension and a card slot. Nothing is added to the session class
  for one feature.
- *Boundaries enforced by lint*, from one architecture file that names each folder's box and the
  boxes it may import.

**Comeni today** (`mendel_api/agent/`, about 2 100 lines; `comeni_ai/agent.py`, 89):
- *Tools are the strong part.* Each tool is defined once (`tools.py`: name, description, typed
  input, typed view, `writes`) and served both in-process and over MCP. A refusal comes back as a
  result the model reads, not an exception.
- *The loop is one procedure.* `_run_turn` (`loop.py`, about 100 lines) does every job at once:
  - checks model access
  - builds the system prompt
  - writes provider-shaped messages (OpenAI `tool_calls` dicts)
  - calls the model and records the invocation
  - dispatches tools
  - builds screen blocks
  - writes them to the database after each step
  - enforces limits
- *Tools are special-cased by name.* `if made.name == "reply"`, `"ask"`, `"suggest_command"` decide
  whether a turn ends and which card appears. A new tool with its own card means editing the loop.
- *The loop is builder-only.* The prompt file, the actor name (`builder-agent`), the global
  `TOOLS` registry filled by import side effects, and a `ToolContext` tied to a draft all belong
  to the builder. No other agent can use it without a copy.
- *History is rebuilt from screen blocks.* `conversation()` reads the turns' display blocks back
  into model messages, keeping only messages and questions. Earlier turns' tool calls and results
  are lost to the model, and the stored shape is the screen's shape.
- *The forge is a second AI stack.* `services/forging_ai.py` (about 450 lines) has its own
  prompts, calls and validation, and `frontend/src/forge/Assistant.tsx` is a second chat.
- *The screen polls the database.* There are no typed events, so the page reads the turn's
  blocks every 2 seconds.

**Target shape (proposed; step 2's spec fixes it):**
- *In `comeni-ai`, pure, with no database:*
  - `Session`: the conversation as model messages, tool calls and results included. It is
    stored as itself, not rebuilt from the screen.
  - `Backend`, the contract, with `ComeniLoop` as the first backend: today's loop without Mendel
    in it, provider-neutral.
  - A typed `Event` stream.
  - `History`, a strategy: the last turns, or a recorded summary.
- *Each tool carries its own outcome:* whether it ends the turn, asks the person, or has a card
  kind. The loop asks the tool and never checks names.
- *An agent is a descriptor:* prompt, tool set, AI door, actor name, model purpose. The builder
  and the forge are two descriptors. Wiener's runners already have this shape
  (`wiener_api/runners/__init__.py`, `KINDS`).
- *Sinks for events:* one writes the turn to the database (today's recording, `ai_invocation`
  included). A later one streams to the page.
- *One chat component* renders events, with card kinds registered per tool.
- *Import boundaries* are added to the existing guards, so `comeni-ai` never imports Mendel and
  the chat never imports a specific agent.

## Not taken

Teammates (named custom agents with their own memory), the connector catalogue, Quick Ask inside
a note, Relevant Notes, licences and plans, and the report-an-issue flow. They are Obsidian- or
product-specific, and none serves building or forging a pipeline.

## How they build it (worth copying as practice)

- **A behaviour map as the regression checklist.** One file per part of the screen, each with
  sub-features, how to reach it, how to drive it and gotchas (`internal-docs/feature-map/`). Agents
  drive those paths in a scratch vault as evidence for a change. Comeni's boards and browser walks
  do this informally. A map for the chat would make "walk it in a browser" checkable.
- **Boundaries enforced by lint**, from one architecture file. Comeni has purity guards; the same
  idea would keep the chat's UI from reaching into a specific agent.
- **A descriptor per backend, one registry naming them all.** This is the same shape as Comeni's
  runners (`KINDS`).

## For the forge (steps 3 and 4)

- The forge's import is exactly a **plan proposal** (b) followed by a **turn diff** (e). The agent
  proposes what it will write, the person approves, and the result is a diff of the contract YAML
  beside the module's `main.nf`, with each AI choice marked for accept or change.
- A **proposal in the queue** is a saved turn diff waiting for review. Its tests and its pull
  request hang off it.
- The forge's chat is the shared chat (f) with forge tools. `@` mentions (c) name contract fields
  and module files.
- The forge needs the shared loop (a) first. Today its AI cannot read the module on its own, ask, or
  explain across turns: it drafts on request.

## Questions for the operator

1. **Open to any agent?** Should outside agents (Claude Code, Codex, OpenCode) be backends
   beside Comeni's own loop, once the restructure in section h is done? If yes:
   - Comeni's loop stays the default, so self-hosting keeps the same capability.
   - An outside agent's own model calls are outside Comeni's records. Only what reaches Comeni's
     tools is recorded, and those writes are recorded as the model's, with the client named.
2. **Step 2's scope.** Recommended:
   - the restructure in section h
   - one chat component
   - the collapsed activity line
   - a diff per turn with undo
   - the context meter
   - compaction by summary
   - `@` mentions and `/` commands
   - queue controls

   Then, if wanted:
   - streaming
   - the *Ask first* mode
   - plan proposals
   - chat history
   - model in the chat
3. **Ask first, or review after?** Should the builder gain a mode where it waits before changing
   the pipeline? Or is "everything recorded, reviewed after" the rule, with the mode kept only for
   the forge's import?
4. **Compaction:** is summarising older turns, with the summary recorded and replayed, acceptable?
   Or should the agent see exactly the last turns, as now?


## The operator's answers (2026-12-08)

1. **Open to any agent, in theory.** Step 2 designs the backend contract so an outside agent
   could plug in beside Comeni's loop, and builds only Comeni's loop on it. No outside backend is
   built now.
2. **Step 2's scope is the recommended list, plus the screen.** That means the restructure, one
   chat component, the per-turn diff with undo, the context meter, compaction by summary, and `@`
   and `/`. The screen work includes the context ring, replies that appear as the agent writes
   them (streaming), and tool calls shown as folded activity lines and cards, as described in
   "The screen, part by part".
3. **Ask first or review after: Claude's call.** *Review after* stays the default, because it
   is how Comeni's tier-4 review works and it never blocks. An *Ask first* mode is added: a tool
   that changes the pipeline waits on a permission card showing the change. Plan proposals are
   left to step 4, where the forge's import needs them.
4. **Compaction by summary: yes.** Older turns are summarised once, and the summary is kept as a
   recorded model reply, so a replay reproduces it.
