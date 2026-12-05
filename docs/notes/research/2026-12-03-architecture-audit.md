# Architecture audit: what each package does, and what the diagrams should show

**2026-12-03.** An inventory of all 13 packages, gathered for the architecture model in
`architecture/` (PR #626). For each package: its responsibility, its inputs and outputs, its
parameters, its entry points and its protocols, against what the diagrams show today. It ends
with every protocol in one table and the diagram work it implies.

**How it was gathered:** every module's own docstring and public names (13 packages, about
60k lines of source), the routers, background jobs, CLI verbs, agent tools, database tables,
env settings and state enums, read from source on this date. Counts are as of this date; the
code is the authority.

**What the model shows today:** each package as a box with one sentence, and its imports
(generated). The containers, with their arrows. Two hand-written stories (a sentence becomes a
pipeline; a run is watched). One generated flow (forging). Nothing below the package box: no
inputs, outputs, parameters, entry points, stored data or state machines.

Legend for the "Shown" column: **yes**, **partly** (named but not drawn as a flow) or **no**.

---

## 1. Summary

| Package | Kind | Lines | Responsibility in one line | Shown now | Biggest gap |
|---|---|---:|---|---|---|
| comeni-core | pure | 10975 | The shared language: contracts, vocabularies, measurements, the saved pipeline, settings, egress payloads | box | Its five groups (declared, goal, plan, artifact, spell) and the egress boundaries |
| mendel-resolver | pure | 7360 | Goal in, pipeline IR out: route backward, decide each choice by tier | box | The routing → tiers → IR pipeline, and the tier ladder with rules |
| mendel-compiler | pure | 6132 | IR to Nextflow, conformance, gates, the `mendel` CLI | box | Emit's outputs (files) and the four gates |
| mendel-authoring | pure | 1221 | Decisions compose a goal; canvas edits become intent; reviews and their invalidation | box | Decisions → goal → blueprint; review invalidation |
| comeni-flow | pure | 523 | A flow declared as stages, nodes and arrows is the program, and draws itself | box | Its interpreter's contract (follow, run, refused) |
| wiener-core | pure | 1619 | Fold Nextflow events into run state; policy; derived views | box | Event kinds → run phases; the policy's intents |
| dag-core | pure | 439 | Deterministic graph layout for the canvases | box | (Little: one function; its two users) |
| comeni-ai | impure (network) | 1414 | Reaching a model: validated generation, closed choices, the agent transport, recordings | box | The four model points that use it; validation of replies |
| comeni-inspect | subprocess | 937 | Measure a sample's head in an isolated process, over a wire protocol | box | The wire protocol and the child process boundary |
| comeni-vendor | impure (network) | 508 | Fetch a tool's source into a layer; pin containers by digest | box | `add` / `check` and digest pinning |
| mendel-forge | mostly pure | 2876 | nf-core catalogue; forging an upstream module into registry files | box + forging flow | Catalogue states; pieces and item moves; publish → release |
| mendel-api | service | 20700 | Mendel's service: the agent, routes, jobs, data, drafts, gates, forge, settings | box | Almost everything: 105 routes, 12 jobs and 5 AI jobs, 28 agent tools, 47 tables |
| wiener-api | service | 4478 | Wiener's service: artifacts, launch, ingest, stream, terminals, retention | box | Launch → ingest → stream; 27 routes; 7 tables |

---

## 2. Package by package

### comeni-core (pure, the shared language)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Typed models every other package speaks: declared registry data, goals, the plan and IR, the saved `pipeline.yml`, how values are written, settings, model-egress payloads, diagnostics | partly | Its five groups as boxes inside the component |
| Groups | `declared/` (contracts, vocabularies, measurements, inspection catalogue, layers and stacking, roles, families, tool tests); `goal/` (what a build has, wants and may constrain; premises; profile); `plan/` (draft graph, decisions, IR, tiers, at-run settings); `artifact/` (pipeline model, lockfile, digests, emitted files, materialise); `spell/` (marks, routes, images, directives) | no | Component view of comeni-core |
| Inputs | Registry YAML (via `yaml_strict`, duplicate keys refused); stored settings; env locks | no | Registry layers → declared models |
| Outputs | Validated models; `Pipeline` (schema 10); content digests; `Verdict` findings; coded diagnostics | no | |
| Parameters | Schema version 10; closed vocabularies (Tier, Grain, InputForm, ReviewLevel, Gate); 10 settings sections | no | |
| Protocols | **Settings resolution:** default → installation store → env lock (`settings/resolve`). **Layer stacking** by position, with displacements recorded. **Egress boundaries:** five declared outbound payloads (below) | no | Settings resolution flow; layer stacking; egress boundaries |
| Egress boundaries | `builder_agent` (AgentRequest), `forge_drafting` (ForgeRequest), `rule_proposal` (RuleProposalRequest), `compiler_repair` (RepairRequest), `publication` (Pipeline) | no | **A "what reaches a model" view**: each boundary, its payload and which container sends it |

### mendel-resolver (pure, decides)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | A typed goal in, a fully evidenced pipeline IR out. Routes backward from wanted outputs to available inputs, then settles every choice by tier | partly (story) | Internal flow: layers → router → premises → resolve → IR |
| Inputs | Goal (wants, haves, constraints, pins, exclusions); data profile (measured facts); the loaded layer stack (`layers.load`); an `AmbiguityResolver` port for what no rule settles; recorded decisions (`ReplayResolver`) | partly | Inputs on the component |
| Outputs | `PipelineIR` with a `Why` on every value; `Ambiguity` questions (tier 4); routing errors (`UnroutableError`, `ConstraintViolation`); pipeline diffs; at-run lookups; measuring steps for missing facts | no | |
| Parameters | Four tiers (structural, convention, data-profiled, ambiguous); rules v2 (`hit: first/unique`, `round`, `then: {fact}`); diagnostic band MD0300–MD0325; `MIN_CASES = 3` for learned rules | no | |
| Protocols | **Resolution:** route → build premises → rules (tier 3) → ask (tier 4) → IR. **Replay:** recorded decisions first, new questions to the fallback. **Rule proposal judging:** cases → evidence → engine judge → replay check | no | **The tier ladder as a flow** (the strongest PI picture); rule proposal pipeline |
| Modules of note | `router` (1114 lines), `resolve` (1433), `at_run` (run-time decisions as Groovy lookups), `measure_steps` (a missing fact adds a measuring step), `rules/` (format, table, validate) | no | Component view of the resolver |

### mendel-compiler (pure, writes Nextflow)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Render a resolved `Pipeline` as deterministic Nextflow DSL2; check modules against their contracts; run gates; the `mendel` CLI | partly | |
| Inputs | `Pipeline` / IR; staged module sources; registry layers (conformance, lint, docs) | no | |
| Outputs | `main.nf`, `nextflow.config`, staged modules, measuring-step launchers, `README.md`, `decisions.html`, a test samplesheet, `pipeline.yml` (via `pipeline_file`), layout for the canvas | no | **An "emit" view: one pipeline in, the files out** |
| Parameters | Gates: `lint`, `preview`, `stub`, `test`; the Nextflow version the config requires; container digests | no | |
| Entry points | CLI `mendel`: `build`, `upgrade`, `emit`, `publish`, `lint`, `conformance`, `docs`, `explain` | no | CLI verbs as a box with arrows to what each reads and writes |
| Protocols | **Gate ladder:** lint → preview → stub → test, each bounded. **Upgrade:** re-resolve, report drift and displacements | no | Gate ladder |

### mendel-authoring (pure, records)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Selected decisions compose a goal; observations and attribution stay outside it. Canvas edits become person-authored intent. A review applies to meaning, and changing a producer invalidates its dependents. Blueprint reveal and diffs | partly | |
| Inputs | Decision rows (selected, retained, retracted); canvas edits; the declared contracts (`ports.Declared`) | no | |
| Outputs | A `Goal`; `Reading` of an edit (intent: absent roles, exclusions, sources); `Blueprint`; `BlueprintDiff`; review applicability | no | |
| Parameters | Actor kinds (person, resolver, agent); fact origins (measured, declared, person); canonical JSON for digests | no | |
| Protocols | **Decision lifecycle:** select / retain / retract / inherit / import. **Review validity:** reviewed while the step's fingerprint matches; superseded on change | no | **Decision lifecycle and review invalidation** |

### comeni-flow (pure, flows that draw themselves)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Declare a flow (stages, nodes, arrows, forks) and run it until it rests; the same declaration draws it (`to_likec4`) | yes (via forging) | |
| Inputs | A `Protocol` (phases, events, commands, refusal code); a snapshot for forks | no | |
| Outputs | `Ran` / `Refused`; the transition table; retry targets; the LikeC4 view | no | |
| Protocols | Construction checks (endpoints, events, outgoing arrows, forks); `follow` / `run` | no | A small "how a declared flow runs" view (optional) |
| Note | Only **one** flow is declared on it today (forging). The builder's old protocol became the agent loop (#463) | | |

### wiener-core (pure, folds runs)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Admit Nextflow webhook events, fold them into run, task and attempt state, decide policy intents, and derive views (overview, timeline, series, spans, measured facts, coloured graph) | partly (story) | |
| Inputs | Nextflow weblog payloads; time as an event (never the clock); the saved pipeline (for the graph) | no | |
| Outputs | `RunState`; `Overview`; `Timeline` lanes; resource `Series`; OpenTelemetry-shaped spans; measured vs decided facts; policy `Intent`s | no | |
| Parameters | Event kinds (9), task status (6), run phase (7), intent kinds (5); `lost_after_ms` (from wiener-api) | no | |
| Protocols | **Run phases:** queued → launching → running → succeeded / failed / cancelled / lost. **Task status:** submitted → running → completed / failed / aborted / cached. **Policy:** relaunch, cancel, escalate, notify, give up | no | **Run lifecycle state machine**; event → state → views fan-out |

### dag-core (pure, layout)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Deterministic positions and orthogonal wires for a directed graph, in integer coordinates; geometry shared with `frontend/src/build/geometry.ts` | box | |
| Inputs / outputs | `Graph` (nodes, edges) → `Layout` (placed nodes, wires) | no | Show its two users: the compiler (build canvas) and wiener-core (run graph) |
| Parameters | Node size, rank pitch, sibling pitch, header height, port row | no | |

### comeni-ai (reaches models)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | One primitive for model access: validated generation against a declared shape, closed choices, conversation helpers, the agent's tool transport, versioned prompts, recorded replies for tests | partly | |
| Inputs | `ModelAccess` (API key, local endpoint, subscription sign-in); a prompt; a reply schema; tool specs | no | |
| Outputs | A validated reply (or `ModelUnavailableError` / refusal); `Usage` metering; `AgentReply` with tool calls | no | |
| Parameters | Provider reply formats (in-prompt, Ollama, OpenAI, Anthropic); optional provider tool enforcement; recorded/recording transports | no | |
| Protocols | **Validated generation:** prompt → transport → parse → validate → (retry) → typed reply | no | Validated generation flow |
| Model points using it | Builder agent turn, forge drafting and chat, forge review, rule proposal | no | **"Where the AI is used" view**: each point, its container, its egress boundary |

### comeni-inspect (subprocess, measures sample heads)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Measure a sample file's head in a separate process, with hard limits, standard library only in the child; the same pieces run whole files inside a pipeline (`measure_cli`) | partly | |
| Inputs | A wire `Request` (piece refs, file heads); the inspection catalogue's codecs, formats and measurers | no | |
| Outputs | A wire `Report` of facts (value or undetermined) | no | |
| Parameters | Head cap (first 4 MB); stream caps (`TooLarge`); piece failures | no | |
| Protocols | **Inspection wire protocol:** API writes a request → child streams once → report JSON back | no | **Inspection sequence**: API/worker → child process → report → facts derived, never logged |

### comeni-vendor (fetches and pins)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Fetch a tool's pinned source into a registry layer; verify vendored contents still match; resolve container tags to digests | box | |
| Inputs / outputs | Upstream module location + pin → files in a layer; image tag → digest | no | |
| Entry points | CLI `comeni-vendor add`, `check`; used by the forge | no | Arrows to GitHub/upstream and container registries |
| Protocols | Pin check (digest of module, digest of contents) | no | |

### mendel-forge (forging and the catalogue)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Read nf-core modules into a catalogue and compare each with the registry; forge an upstream module into registry files (pieces, items, revisions), assemble and prove them, test them, publish a pull request, cut releases | partly | |
| Inputs | An nf-core git clone; the registry an installation loads; model replies (validated before storing); test results from Wiener | no | |
| Outputs | Catalogue snapshot; per-module `State`; a draft registry layer; a test pipeline; a pull request; release fragments | no | |
| Parameters | Seven pieces (questions, contract, parameters, vocabulary, rules, tests, measurers); item moves (draft, revise, add, propose removal, answer, write, approve, change, reject, remove); item status (proposed, approved, rejected, removed, reopened) | no | |
| Protocols | **Forging flow** (declared; drawn). **Catalogue state:** imported / update / not imported / unknown / gone / in review / merged. **Item lifecycle** per move | yes (flow), no (others) | Catalogue state; item lifecycle; publish → merge → release |

### mendel-api (Mendel's service)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Everything Mendel does in the world: the builder agent and its loop, decisions and drafts, data scanning, gates, the forge's storage and jobs, rule proposals, registry following, settings, retention, MCP | partly | Component view by area |
| HTTP routes (105) | `/pipeline` (21), `/pipeline/authoring` (15), `/data` (18), `/forge` (24), `/settings` (6), `/settings/models` (6), `/rules` (5), `/registry` (4), `/tool-tests` (3), `/health` (2), `/attention` (1); MCP at `/api/mcp` | no | One box per route group, with what each reads and writes |
| Background jobs (mendel-worker) | gate runs, folder scans, catalogue sync, forge tests (run, poll), publish, merge, poll pull requests, cut release, follow registry releases; crons: lost gates (15 min), retention (04:00), catalogue (03:00), forge tests (30 s), PRs (1 min), releases (hourly) | no | **Jobs view**: queue → worker → what each job touches |
| AI jobs (ai-worker) | builder agent turn, forge drafting, forge chat, forge review, rule proposals | partly | |
| Agent tools (28) | Read: `read_goal`, `read_pipeline`, `read_step`, `read_facts`, `read_rules`, `read_data`, `find_tools`, `list_vocabulary`, `what_is_needed`. Change: `want`, `have`, `set_fact`, `choose_tool`, `exclude_tool`, `switch_role`, `switch_input`, `set_value`, `keep_whole`, `undo`, `name_pipeline`, `add_reference`, `set_reading_rule`, `apply_fix`. Build: `resolve`, `compile`. Talk: `ask`, `reply`. Console: `suggest_command` | no | **The agent loop** with its four kinds of tool, the one writer (`changes.apply`) and the revision check (MI0201) |
| Stored data (47 tables) | Decisions (12 kinds, each with revisions); observations and evidence; drafts; authoring sessions and turns; AI invocations; gate runs; analysis data; forge (adaptation, item, revision, review, test run, pull request, release, step, message); catalogue; rule proposals; installation settings; retention sweeps | no | Data view: which container writes which group |
| Env settings (22) | data roots, registry roots and own layer, draft root, Wiener URL and token, registry repo, database and Redis, AI context tokens, AI job limits, MCP token, agent step/token/history limits | no | |
| Protocols | **Agent turn:** person's message → queued turn → model ↔ tools until a reply or an ask → turn ends. **Draft:** open → keep (writes `pipeline.yml`) → delete. **Gate:** queued → running → passed / failed. **Data:** tick folders → scan → pair into samples → measure → facts derived. **Rule proposal:** cases → model proposes → engine judges → approve / reject → installation layer | partly (agent, in story) | **Agent turn sequence; data scan sequence; gate states; rule learning** |

### wiener-api (Wiener's service)

| Aspect | What | Shown | Diagram to add |
|---|---|---|---|
| Responsibility | Store gated pipeline artifacts by digest; submit and launch runs; receive Nextflow events; record and stream them; terminals; cancel; read results and measured facts; telemetry; retention | partly | |
| HTTP routes (27) | Public: `/artifacts`, `/runs` (submit, list, summary, one run, events, graph, overview, tasks, series, timeline, results, measured, cancel, delete), `/runs/{id}/stream` (WebSocket), `/settings`, `/retention/last`, `/api/health`. Terminal app: console and shell WebSockets, commands, exec. Ingest app (separate): `POST /events/{run_id}/{secret}` | no | **Three apps** (public, ingest, terminal) as separate boxes |
| Background jobs | launch, requeue queued, heartbeat (every 5 min, marks lost runs), retention (04:00), clear ended work (every 5 min) | no | |
| Stored data (7 tables) | `run`, `run_event` (the only record that is not a projection), `run_task`, `run_intent`, `run_artifact`, `wiener_setting`, `retention_sweep` | no | |
| Env settings (13) | database and Redis, artifact and work roots, data roots, ingest URL, API token, lab id, container profile, lost-after time, OTLP endpoint, stream length and TTL | no | |
| Protocols | **Launch:** artifact uploaded → run submitted → queued → worker launches Nextflow with a report config → events posted to ingest with a per-run secret → folded and recorded → streamed. **Cancel** (the only verb). **Telemetry** export (opt-in) | partly (story) | **Run lifecycle with the ingest secret**; terminals and host control |

---

## 3. Every protocol in one place

| Protocol | Declared where | States or steps | Shown now | Proposed view |
|---|---|---|---|---|
| Forging a tool | `mendel_forge/forging/protocol.py` (on comeni-flow) | asking → drafting → reviewing → assembling → assembled → testing → tested → publishing → in review → merged | **yes**, generated | keep |
| Builder agent turn | `mendel_api/agent/loop.py` | message → queued turn → model ↔ tools (read, change, build) → reply or ask → turn ends; limits: steps, tokens, history | partly (story) | sequence: agent turn |
| Tier ladder | `mendel_resolver/resolve.py`, `comeni_core/plan/tiers.py` | structural → convention → data-profiled (rule) → ambiguous (AI or person, flagged) | partly (story `alt`) | dedicated flow for the PI |
| Decision lifecycle | `mendel_authoring/decisions.py`, `decision_models.py` | select, retain, retract, inherit, import; review: reviewed → superseded / removed | no | state view |
| Data scan | `mendel_api/services/data/` | tick folders → scan → pair (reading rule, fixes) → inspect heads → facts derived → bindings at run | no | sequence: data |
| Inspection wire | `comeni_inspect/wire.py`, `child.py` | request → child streams once → report | no | sequence (part of data) |
| Gate run | `mendel_api/services/gates.py`, `comeni_core/artifact/gates.py` | queued → running → passed / failed; levels lint → preview → stub → test | no | state + ladder |
| Draft keep | `mendel_api/services/drafts.py` | open → kept (writes `pipeline.yml`) → zip / decisions report → deleted | no | sequence |
| Run lifecycle | `wiener_core/state.py`, `wiener_api/services/launcher.py` | queued → launching → running → succeeded / failed / cancelled / lost | partly (story) | state view |
| Nextflow event ingest | `wiener_api/routes/ingest.py`, `wiener_core/events.py` | POST with per-run secret → admit → fold → record → stream | partly (story) | in run sequence |
| Run policy | `wiener_core/policy.py` | intents: relaunch, cancel, escalate, notify, give up | no | small state view |
| Rule learning | `mendel_resolver/proposals.py`, `mendel_api/services/proposals.py` | ≥ 3 cases → model proposes rows → engine judges and replays → person approves / rejects → installation layer | no | flow |
| Catalogue state | `mendel_forge/state.py` | imported, update, not imported, unknown, gone, in review, merged | no | state view |
| Forge item lifecycle | `mendel_forge/forging/rules.py`, `model.py` | proposed → approved / rejected / removed → reopened | no | state view |
| Registry following | `mendel_api/services/registry_releases.py` | hourly check → new release → the app follows (`active_registry`) | no | in forge/release flow |
| Settings resolution | `comeni_core/settings/resolve.py` | default → installation store → env lock (lock wins, says why) | no | small flow |
| Layer stacking | `comeni_core/declared/layered.py` | layers by position; displacements recorded; installation's own layer on top | no | small view |
| Model egress | `comeni_core/egress/boundaries.py` | five boundaries, each a declared payload | no | **"What reaches a model"** view |
| MCP | `mendel_api/agent/mcp.py` | same tools, bearer token, off without one | no | in agent view |
| Retention | both services' `retention.py` | daily sweep 04:00; runs by outcome and age | no | note on jobs view |

---

## 4. The diagram work this implies, in order

Each item is a view to add to `architecture/`, smallest useful set first. **Bold** items are
also for the PI.

1. **The tier ladder**: a flow from a choice to tier 1, 2, 3 or 4, with who decides, what is
   recorded and what is flagged. The single most important picture for non-technical readers.
2. **What reaches a model**: the five egress boundaries, their payloads, which container sends
   each, and what never leaves (paths, file contents).
3. **Your data, from folder to facts**: tick → scan → pair → inspect (child process) → facts
   derived, never logged → bindings at run time.
4. **A run's life**: run phases as a state view, with the ingest secret, folding, streaming,
   lost runs and cancel.
5. The agent turn: the loop, its four kinds of tool, the one writer, the revision check, the
   limits, MCP.
6. Emit and gates: one pipeline in; `main.nf`, config, modules, README, decisions report out;
   the gate ladder.
7. Decision lifecycle and review invalidation.
8. Background jobs: every job and cron, on which worker, and what each touches.
9. Inside comeni-core and inside the resolver: their groups as components.
10. The forge beyond forging: catalogue states, item lifecycle, publish → merge → release →
    the app follows.
11. Rule learning: from people's answers to an installation rule.
12. Stored data: which container owns which tables.

**What makes these maintainable:** items 1, 4 and 10 are state machines already declared as
enums. Generating them from the enums (like forging) would keep them true for free, but they
are not declared on `comeni_flow`, so their transitions are not in data. Declaring them there
is a code change, out of scope here. The rest are hand-written views whose elements
`likec4 validate` keeps honest.
