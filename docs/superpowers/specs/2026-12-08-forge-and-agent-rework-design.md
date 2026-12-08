# The forge and agent rework: a five-step programme

Status: agreed with the operator in conversation (2026-12-08). Each step gets its own spec and
plan when it starts; this page fixes the order, what each step hands to the next, and the
decisions already made. Plan: [2026-12-08-forge-and-agent-rework.md](../plans/2026-12-08-forge-and-agent-rework.md).

## Intent

The operator dislikes using the forge. It is confusing, the code it writes is never shown, and
importing a module is easier by asking a command-line agent. What the operator wants: ask for an
import, the import is done, and they accept or change its choices while seeing the code.

The cause is partly structural. The forge is not an agent: it is a fixed flow (`asking →
drafting → reviewing → assembling → …`, `mendel_forge/forging/protocol.py`) in which the AI
drafts only when a person presses a button. The builder became a tool-using agent in #463
(`mendel_api/agent/`, on `comeni_ai/agent.py`); the forge never did.

The operator also wants Comeni's agent itself improved. Obsidian Copilot
(`logancyang/obsidian-copilot`) is the reference they admire: its agent, its chat and its
handling of context and tokens. Improving the shared agent helps the builder now and the forge
later.

## The five steps

| # | Step | Produces | Starts when |
|---|---|---|---|
| 1 | Audit Obsidian Copilot | A feature map: each feature, how it is built, what Comeni has, adopt / adapt / skip | now |
| 2 | Upgrade the agent and chat (`comeni-ai`, the builder's chat) | Spec and plan from the operator's picks in the map; then code | the operator has picked from the map |
| 3 | Audit the forge against update bots | A second map: Renovate, Dependabot, conda-forge's autotick bot, Bioconda's bot, against today's forge | step 2's agent shape is settled |
| 4 | Rework the forge | Spec, plan and code: a proposals queue with a chat beside it, opt-in | step 3's map is accepted |
| 5 | One measuring piece (#524) | #524's own spec and plan, drafted through the reworked forge | step 4 is merged |

Steps run in order; each one's output is the next one's input. A step's spec may change a later
step's row here; record it in that step's spec and update this table.

## Decisions already made

- **Ideas, not code.** Obsidian Copilot is AGPL-3.0; Comeni is Apache-2.0. Nothing is copied
  from it: no source, no prompt text, no assets. Audits describe behaviour and structure in
  prose, and Comeni's implementation is written fresh.
- **The forge is off by default.** It is switched on when Comeni starts (for example
  `make dev FORGE=on`, following `MEMORY=forget`'s overlay pattern, or a `COMENI_FORGE`
  setting; step 4 picks). With it off, the Forge tab and its routes are absent and nothing
  contacts nf-core. Today it is always on.
- **The forge's screen is a proposals queue, Renovate-style.** Each proposal (a new import, or
  an upstream version bump) shows what changed upstream, the diff of what the forge will write
  (the contract YAML next to the module's `main.nf`), its tests, and the AI's choices marked
  for accept or change. A dashboard lists what is pending, open and ignored.
- **The chat stays first-class.** Beside the queue, a person makes changes and asks for
  explanations in a chat. That is why step 2 matters for the forge.
- **Local first.** Comeni runs on a lab's machine, not as an always-on service. Anything
  automatic (noticing a new upstream version) happens while Comeni runs with the forge on.
- **The AI boundary holds.** Every AI choice stays the AI's, with its reason, reviewable
  (tier 4); the person can change anything directly. New agent features go through declared AI
  points and typed payloads, as today.

## Non-goals

- Turning Comeni into an Obsidian plugin, or matching Copilot's look pixel for pixel.
- Unattended publishing: a forged change still needs a person's approval and a pull request.
- Running the forge as a hosted bot.

## Left to each step

Each step's spec decides its own scope from the previous output: which Copilot features to
build (2), which bot behaviours fit a local tool (3), the screen, the opt-in mechanism and the
forge's agent tools (4), and #524's trust rule for server-run code (5).
