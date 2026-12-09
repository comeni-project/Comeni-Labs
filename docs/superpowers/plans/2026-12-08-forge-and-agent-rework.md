# Plan: the forge and agent rework

Spec: [2026-12-08-forge-and-agent-rework-design.md](../specs/2026-12-08-forge-and-agent-rework-design.md).
Branch `docs/forge-ai-rework` for step 1. Step 1 is detailed below; steps 2–5 each get their own
spec and plan when they start, and are listed here as gates so the order is kept.

Execution: Claude implements the plan itself (CLAUDE.md); reviewers only on request.

## Step 1: audit Obsidian Copilot (estimate: one session)

Output: `docs/superpowers/specs/2026-12-08-obsidian-copilot-audit.md`. No code changes.

Rule for every task: describe, never quote. No source lines, prompt text or assets from the
AGPL repository enter Comeni's repository; file paths and names in their repo may be cited.

- [x] 1. **Pin the source.** Shallow-clone `logancyang/obsidian-copilot` into the session
      scratchpad (never into this repository). Record the commit SHA, date and licence at the top
      of the audit. Map its top-level layout to the areas in task 2.
- [x] 2. **Read it by area**, writing prose notes per area (in the scratchpad):
      - a. **The agent.** Is it Copilot's own loop, or a harness over external agents
        (its README names OpenCode, Claude Code and Codex)? How turns, tools and stopping work.
      - b. **Tools and permissions.** What tools exist, how a person grants or limits them,
        what asks before acting.
      - c. **Context.** @-mentions, attached files, `/` saved prompts, skills; how context is
        chosen, trimmed or summarised as a conversation grows.
      - d. **Tokens and cost.** The context and cost meter: what it counts, where the numbers
        come from, what it shows.
      - e. **Proposed edits.** How the AI's changes are shown (diff), accepted or rejected, one
        by one or together.
      - f. **The chat UI.** Layout, message kinds, tool-call display, streaming, history, how a
        long conversation stays readable.
      - g. **Models and settings.** Provider access, a model per agent, local models.
- [x] 3. **Inventory Comeni for the same areas**, with file references:
      `packages/comeni-ai/src/comeni_ai/` (`agent.py`, `chat.py`, `tool_policy.py`, `access.py`,
      `prompts.py`), `packages/mendel-api/src/mendel_api/agent/` (`loop.py`, `tools.py`,
      `chat.py`, `mcp.py`), the builder's chat in `frontend/src/build/`, and the forge's
      `frontend/src/forge/Assistant.tsx` and `mendel_forge/forging/`. Verify each claim in code,
      not in older notes.
- [x] 4. **Write the feature map.** One section per area: what Copilot does, how it builds it,
      what Comeni has today, and **adopt / adapt / skip** with a one-line reason and a rough
      size. Respect the spec's boundaries (declared AI points, tier 4, no data outside declared
      payloads). Close with:
      - **For the forge (step 3–4):** what bears on the proposals queue and its chat;
      - **Questions for the operator:** the picks that become step 2's scope.
- [x] 5. **Check and hand over.** Re-read the audit for any quoted source or prompt text and
      rewrite it as prose. Run `make doc-sizes links doc-paths`. Commit the spec, this plan and
      the audit; the operator picks from the map.

## Step 2: upgrade the agent and chat (gate)

- [x] Operator's picks from the map recorded in the audit (2026-12-08).
- [ ] Brainstorm → spec `docs/superpowers/specs/<date>-agent-upgrade-design.md` → plan → build.

## Step 3: audit the forge against update bots (gate)

- [x] Step 2's agent shape settled (spec approved, built; merge pending).
- [x] Audit written 2026-12-09: `docs/superpowers/specs/2026-12-09-forge-update-bots-audit.md`.
- [ ] Operator's picks recorded in the audit.
- [x] Audit Renovate, Dependabot, conda-forge's autotick bot and Bioconda's bot against today's
      forge (`packages/mendel-forge/`, `frontend/src/forge/`): proposals, dashboards, version
      detection, tests before review, grouping, ignore rules. Same adopt / adapt / skip shape,
      filtered by "local first".

## Step 4: rework the forge (gate)

- [ ] Step 3's map accepted.
- [ ] Spec covering the proposals queue with its chat, the forge as an agent on step 2's loop,
      the opt-in switch (off by default), and what replaces the Tool / Tests / Publish pages →
      plan → build → browser walk.

## Step 5: one measuring piece, #524 (gate)

- [ ] Step 4 merged.
- [ ] #524's brainstorm → spec → plan, including the trust rule for server-run code.

## Deviations

- Step 1, task 2: Copilot keeps its own behaviour inventory (`internal-docs/feature-map/`); it was
  read first and the code checked behind it, rather than reading 2 000 files area by area.
- Step 1, task 2a answered a premise: Copilot's agent is a client for OpenCode, Claude Code and
  Codex (ACP and the Claude Agent SDK), not its own loop. The audit weighs that against Comeni's
  rules instead of treating Copilot's loop as a model to copy.
- Step 1, task 3 found that the forge's AI is not on the agent loop (`services/forging_ai.py`
  makes one drafting call per piece) and has its own chat (`frontend/src/forge/Assistant.tsx`).
