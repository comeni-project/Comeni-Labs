# Audit 4 fixes: the three plans at a glance

Audit 4 (abstraction, recorded in [the audit notes](../../notes/audits.md#4-abstraction)) found
about 65 problems, grouped as X1 to X20. The operator's ruling on 2026-12-21: fix them all in
0.0.5, and give rule conditions **one good abstract parser**. Three plans do it. Each was written
by one agent and checked against the code by a second; the writer then revised it for every
finding the reviewer raised, and recorded any disagreement under "Review rulings" in its plan.
**No code has changed.** The plans wait for the operator's approval.

| Plan | Fixes | Tasks | Reviewer found (critical / important / minor) |
|---|---|---|---|
| [1. One condition parser](2026-12-21-one-condition-parser.md) ([design](../specs/2026-12-21-one-condition-parser-design.md)) | X2, X16, measured-fact kinds of X15 | 15 | 7 / 10 / 8 |
| [2. Kinds as classes, served to the browser](2026-12-21-kinds-as-classes.md) ([design](../specs/2026-12-21-kinds-as-classes-design.md)) | X7, X9, X10, X11, X15, X19, the Claude-model test of X16 | 14 | 6 / 12 / 12 |
| [3. Bugs and plumbing](2026-12-22-bugs-and-plumbing.md) ([design](../specs/2026-12-22-bugs-and-plumbing-design.md)) | X1, X3 to X6, X8, X12 to X14, X17, X18, X20 | 17 | 7 / 10 / 8 |

The plan 3 reviewer checked ownership across all three: every finding, X1 to X20 and each
numbered finding in the raw reports, has exactly one owner.

## The pattern all three share

Where something comes in kinds: one interface, one class per kind, one registry listing them,
one lookup that asks each class whether it claims a value (exactly one may). Callers loop over the
registry or ask the object; nothing outside the classes compares a kind's name. Each family gets a
guard test that fails against today's code, with a row in the guard ledger. Where the browser
shows a kind, its words, fields and tone come from the API, not from a copy in the browser.

## Plan 1: one condition parser, and the building engine

**What was found.** A rule's condition (`">= 70"`, `{in: [...]}`, `{not: ...}`) is read by about
ten parsers that disagree. A condition the validator accepts, `">= 70.0"` on a whole-number fact,
crashes the build (reproduced). `"< beta"` gets three different answers. A one-fact table with
`> 70` and `< 70` passes as complete, although no row covers 70. Measured-fact kinds (whole
number, number, ordered, key, sample, yes/no) are branched on in about ten files. "Does this
output fill this input" is written thirteen times; emitting the pipeline files, nine; the facts a
goal supplies, three.

**What it does.**
- `comeni_core/logic/condition.py`: `Expectation` and one class per test (`Absent`, `Present`,
  `Not`, `In`, `Compare`, `Equals`), listed in `EXPECTATIONS`; `When` maps a fact to its
  expectation. A condition is parsed once, when its file loads; a bad one is refused there
  (new code MD0350), naming the file, the decision and the fact. Files save back exactly the text
  written, so digests and the stored examples do not change.
- `comeni_core/declared/fact_kinds.py`: `FactKind`, one class per measured-fact kind, which
  checks a value, orders values and writes its samplesheet code.
- One coverage algorithm for one fact or many.
- `Alternative.accepts` for "does this output fill this input"; `emission.emitted(pipeline)` for
  the files; one `GOAL_FACTS` list; a `Call` structure instead of re-reading emitted text; `Route`
  and `Unit` classes for settings decided at run time.

**Where it touches.** comeni-core (conditions, fact kinds, contracts, goal), mendel-resolver
(rules, router, coverage, proposals), mendel-compiler (emit, samplesheet, directives),
mendel-api (module page, data kinds, build, candidates), mendel-agent (what the agent reads),
`tools/generate_types.py`. No registry change: registry v0.9.2 uses only conditions the new parser
reads the same way.

**What changes for a person.** A badly written rule is refused when the registry loads, not in
the middle of a build. Four table shapes that load today are refused (none is in the registry).
Value-check messages use one wording.

## Plan 2: kinds as classes, served to the browser

**What was found.** The run phases that count as ended are written about 13 times; "launching"
has no word on screen; two colour schemes disagree. The 17 kinds of change are handled by four
separate if-chains, and a kind missing from one is described as "selected the evidence for…". The
chat calls any tool it does not know "a change", and five tools have no label. Runner kinds are
labelled in five places, model providers in five or six (`lmstudio` against `lm_studio`), and two
different tests decide "is this a Claude model". Forge piece kinds, data-source kinds and report
blocks are branched on outside their registries; the Markdown report drops the download block. The
browser re-implements input rules and calls every file in a subfolder an index.

**What it does.**
- `RunPhase` owns whether it is ended, its words and its tone; one `ENDED` set.
- Runners own their label, fields and whether they run remotely; data sources own the settings
  they give a run (`DataSource.environment()`); output kinds classify result files on the server.
- `ChangeHandler` per change kind (`services/change_kinds.py`); tools carry their own family and
  whether they write; one function decides which tool results are never logged.
- `Dialect` per model format (`comeni_ai/dialects.py`) and `Provider` per provider
  (`comeni_core/settings/providers.py`), replacing the hand lists and both Claude tests.
- Forge piece kinds gain the behaviour that sat outside them; `PROOFS` and `CLI_SHAPES`
  registries.
- Each report block renders its own Markdown and HTML.
- `RuleShape` for input rules; the server says what an input blocks and brings.
- Two read-only endpoints: `GET /api/wiener/kinds` (phases, runners, sources, outputs) and
  `GET /api/kinds` (providers); the browser keeps only one table of its own, tone to colour.

**Where it touches.** wiener-core (state), wiener-api (runners, sources, outputs, launcher,
retention, deletion, telemetry, routes), mendel-api (changes, settings catalogue), mendel-agent
(tools, events), comeni-ai, comeni-core (settings, constraints), mendel-forge (pieces, workshop),
comeni-report (blocks, run sections), and in `frontend/src` the run pages, runners, settings,
chat summary, input forms, outputs and model-call panel. Regenerated API clients.

**What changes for a person.** The same words and colours for a run's state everywhere; the
right labels in the chat; nested result files filed correctly; the Markdown report keeps its
download link.

## Plan 3: bugs and plumbing

**What was found.** `make demo-seed` is broken (reproduced; caused by removing the drawing path in
`c10c2070`; its test mocked the API). The forge counts a crashed inspection as a file it read.
Some references are never offered (`.gff3`, HISAT2 and STAR indexes). Two rules decide what is a
file, so `file://`, `~` and `gs://` paths pass the submit check and are never delivered
(reproduced). A lost run reads "running" in its report. The code says it is version 0.1.0
(reproduced). A step card lists a value twice. Sizes and times are formatted three ways. Demo runs
write the run tables by hand. The agent reads the stored build as raw data, outside the draft lock.
Starting a run is checked three different ways. CI copies `make check` by hand and has drifted.

**What it does.**
- The demo seed imports its starter; a request checker tests every seed request against the
  real routes, so a mocked API can no longer hide this.
- One inspection launcher (`comeni_inspect.launch`) used by the forge, the API and the harness;
  a crash or empty answer is unreadable.
- Types declare their file extensions (registry v0.9.3); references are matched by them.
- One file rule in `comeni_core.data.placement`, used to admit, place and download; `~` and
  unsupported schemes are refused with a coded reason.
- Lost and launching become events the run's history records; no database migration.
- Versions read from the installed package; one `format.ts` for sizes and times; the server says
  how each value stands, and the step card reads it.
- One admission (`wiener_api.services.admission`) for submit, preview and launch.
- Typed readers for the build, scans, parameter shapes, the pipeline file and the run-outputs
  layout.
- CI runs `make check` and builds every package; one Nextflow pin; shared Compose settings; a test
  that every Wiener route reaches Wiener.

**Where it touches.** `tools/seed_demo.py`, comeni-inspect, mendel-forge (prove, harness),
mendel-api (inspect, references, data kinds, build), comeni-core (placement, params, outputs,
pipeline), wiener-core and wiener-api (projection, worker, launcher, artifacts, admission, demo),
mendel-agent (builder, view, chat), `frontend/src` (formatting, step card, value marks), CI,
Compose, nginx and Vite, and the registry (v0.9.3).

## Order

Plan 3 tasks 1 to 8 first (they fix what plan 2 builds on), then plan 1, then plan 2, then plan 3
tasks 9 to 17. Plan 1 lands before plan 2 task 13 (both change `constraints.py`). Plan 2 task 1
lands before plan 3 task 9 (lost runs). Each plan's "Order" section gives the reasons.

## Decisions for the operator

- **Approve the three plans**, or say what to change.
- **Lost runs and telemetry:** a run lost for good exports no outcome (plan 3). Should it?
- **References:** may a person supply a HISAT2 or STAR index as a reference (plan 3)?
- **Nextflow floor:** emitted pipelines require 25.10.4; Comeni runs 26.10.2 (plan 3).
- **Words to choose:** phrases for five chat tools and for unknown tools, the words for older
  model-call purposes, the input-rule wording, the SSH scheduler wording (plan 2); the size and
  time text, the new unplaceable-file message and the value-standing headings (plan 3).
- **To check before work starts:** whether the ChatGPT route refuses temperature 0, and whether
  OpenRouter's Claude ids honour cache marks (plan 2).
- **Registry v0.9.3** will be needed for file extensions (plan 3, task 11).

## What it cost

Audit: 10 agents, 883k tokens. Plans: writers about 191k, 212k and 226k each, revision included; reviewers
181k, 143k and 144k.
