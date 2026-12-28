# Audits

Started 2026-12-19, after the app was found to save and run a different pipeline from the one its
engine built. One question, asked of each part of Comeni:

> **Is there one source of truth, and does everything else read it?**

## How an audit is done

1. **Trace** every place the information is created, copied, changed in form or read.
2. **Measure** the loss: send varied cases through each route and compare them. Reading the code is
   not evidence.
3. **Reproduce** each finding in the app's own routes or a real run, and say which were only read.
4. **Record** it here, with what was not checked.
5. **Design** the fix with a guard that makes the fault impossible, not only repaired. The operator
   approves it before code changes.

Severity: **wrong result** (a person gets a wrong answer), **misleading** (the screen or record says
something untrue), **fragile** (right today, with nothing keeping it so).

**The plan** for what audits 1 to 3 found:
[One source of truth](../superpowers/plans/2026-12-20-one-source-of-truth.md).

## The series

| # | Part | State | Where |
|---|---|---|---|
| 1 | The pipeline: decisions → engine → file → run, and its drawings | audited; design approved 2026-12-19; fixed for 0.0.5, re-audited 2026-12-21 | [design](../superpowers/specs/2026-12-19-one-pipeline-design.md) |
| 2 | Data: files on the machine and in buckets → local, SSH, AWS, Azure → results home | audited; design approved 2026-12-20; fixed for 0.0.5, re-audited 2026-12-21 | [design](../superpowers/specs/2026-12-20-one-dataset-design.md) |
| 3 | Identity: one object and one digest for each thing on paths 1 and 2 | audited; design approved 2026-12-20; fixed for 0.0.5, re-audited 2026-12-21 | [design](../superpowers/specs/2026-12-20-one-identity-design.md) |
| 4 | The wide audit: seven kinds of problem in every part of the code; takes in the forge, runs, what the agent is told, settings, and registry releases, once proposed as audits 4 to 8 | abstraction, 10 agents; recorded 2026-12-21; not fixed | [plan](../superpowers/plans/2026-12-21-wide-audit.md) |

## 1. The pipeline

| Finding | Severity | Evidence | Fixed |
|---|---|---|---|
| P1 A value the person sets is not saved or run | wrong result | app routes | Task 2 |
| P2 A tool chosen per sample runs on every sample | wrong result | yeast run | Task 2 |
| P3 Open facts (strandedness) are never asked or recorded | wrong result | yeast run | recorded, Task 2; asked, Task 11 |
| P4 Alternatives, premises and layers are missing from the file | misleading | comparison, 13 goals | Task 2 |
| P5 *Changed since saved* misses a changed value | wrong result | app routes | Task 2 |
| P6 Reopening a file reports no difference when values are gone | misleading | app routes | Tasks 2 and 4 |
| P7 The Run page draws today's pipeline, samples and references | misleading | code | Task 10 |
| P8 Pictures leave out branches that join again | misleading | yeast canvas | Task 9 |

## 2. Data

Details and evidence are in the design, under the same numbers.

| Finding | Severity | Evidence | Fixed |
|---|---|---|---|
| D1 Samples read each other's files on AWS, Azure and SSH | wrong result | staging code | Task 6 |
| D2 Labels and left-out marks move to another sample | wrong result | app routes | Task 5 |
| D3 A file changed after measuring is run with the old facts | wrong result | app routes | Tasks 5, 7 |
| D4 A stated fact hides samples that measure otherwise | wrong result | merge code | Task 5 |
| D5 A linked file is named after its target | misleading | app routes | Task 5 |
| D6 Results lost on the way home read as success | misleading | session code | Task 7 |
| D7 A run does not record which data it used | misleading | yeast run | Tasks 7, 10 |
| D8 A failed upload leaves the run queued, until a restart starts it again | misleading | launch code | Task 7 |
| D9 Renamed files are not found on a cluster (older pipelines) | fails | staging code | Task 6 |
| D10 One failed scan empties the samples | misleading | app routes | Task 5 |
| D11 Uploads hold a database lock, one file at a time | fragile | read | Tasks 6, 7 |
| D12 Two rules decide which cells are files | fragile | read | Task 6 |

## 3. Identity

| Finding | Severity | Evidence | Fixed |
|---|---|---|---|
| I1 A sample's name is run as a command; a space stops the run | wrong result, unsafe | real Nextflow | Task 5 |
| I2 Opening a file misses 51 fields that change what runs | wrong result | field by field | Task 4 |
| I3 102 fields that run nothing make another pipeline | misleading | field by field | Task 4 |
| I4 Changed tool code counts as the same pipeline and is not checked | wrong result, unsafe | Wiener's routes | Task 4 |
| I5 Outputs guess their sample from the file name | misleading | read | Task 10 |
| I6 A hash of a path looks like a hash of a file | fragile | read | Task 5 |
| I7 Many classes for one thing | fragile | counted | Task 12 |

## 4. Abstraction

Run 2026-12-21: ten agents, two per part (building; agents and the build service; running; what
people see; setup and release), each blind to the other and to audits 1 to 3, each looking for one
source of truth (A1), branching on a kind (A2), two ways to do one thing (A3), doing another's job
(A4) and going around the owner (A5). [Plan](../superpowers/plans/2026-12-21-wide-audit.md). Raw
reports, unverified, are in `.superpowers/audit-4/` (not published). About 65 findings, grouped
here. **Found by** counts agents; **Evidence** says whether it was reproduced here, run by the agent,
or only read.

| Finding | Severity | Found by | Evidence |
|---|---|---|---|
| X1 `make demo-seed` sends a drawing the draft route now refuses; its test mocks the API (broken by `c10c2070`) | fails | 1 | reproduced |
| X2 Rule conditions are parsed in about ten places that disagree: a condition the validator accepts (`>= 70.0`) crashes the build; a one-fact table with `> 70` and `< 70` passes as covering 70 | wrong result | 2 | crash reproduced; coverage run by agent |
| X3 The forge counts a crashed or out-of-memory inspection as a file read: it ignores the exit code | wrong result | 1 | read here |
| X4 References are matched by the last word of their type, so `.gff3` and HISAT2 indexes are never offered | wrong result | 1 | run by agent |
| X5 Two rules decide which parameter is a file: `file://`, `~` and `gs://` pass admission and are not placed (D12 fixed the cells, not the launcher) | wrong result on a remote runner | 2 | reproduced |
| X6 `lost` is written on the run's row outside the fold, so the report and telemetry say `running` | misleading | 1 | read here |
| X7 Run phases: the ended set is written about 13 times; `launching` has no word; two colour schemes disagree | misleading | 4 | `launching` reproduced |
| X8 `__version__` and both APIs' OpenAPI say 0.1.0 in a 0.0.5 release | misleading | 2 | reproduced |
| X9 Change kinds are four if-chains in `changes.py`; a kind missing from one reads "selected the evidence for…" | misleading | 3 | read |
| X10 The chat counts any tool it does not know as "made a change"; five builder tools have no label | misleading | 2 | read here |
| X11 The Markdown report says the pipeline is attached; only the HTML page carries it | misleading | 1 | read here |
| X12 A step card lists an optional value twice, once as "settled by a rule" | misleading | 1 | read |
| X13 Three byte formatters and two "time ago" formatters give different text | misleading | 1 | run by agent |
| X14 Demo runs write Wiener's tables in SQL, around the fold | misleading | 2 | read |
| X15 Kinds without one class each: runner kinds (labels and fields in five places), model providers (five or six places; `lmstudio` against `lm_studio`), forge piece kinds beyond `KINDS`, measured-fact kinds, data-source kinds inside runners, report block kinds | fragile | 2 to 4 each | read |
| X16 One check written many times: "does this output fill this port" (ten), `emit` with `emit_config` and the file names (nine), the goal's facts (three), two "is this Claude" tests | fragile | 1 to 2 each | read; Claude run by agent |
| X17 Raw dicts beside a typed owner: the agent reads and writes the stored build as a dict; scan state from JSON; `stage`/`pattern` parameter shapes | fragile | 2 to 3 | read |
| X18 The submit route checks admission itself; preview and launch each check a different subset | fragile | 2 | read |
| X19 The browser re-implements input rules and a model's temperature rule; outputs in a subfolder are all called indexes (`multiqc_data/`) | fragile | 1 each | read; indexes run by agent |
| X20 CI repeats `make check` by hand and has drifted (docs status, doc sizes, architecture skipped on PRs); builds 3 of 15 packages; Nextflow pinned in three places, unpinned in CI; Compose and path prefixes copied | fragile | 2 | read |

**Fixed by plan 3** ([bugs and plumbing](../superpowers/plans/2026-12-22-bugs-and-plumbing.md),
2026-12-22): X1 `f189f6f2`; X3 `4fa0be3d`; X4 `b4868f56`, matching by declared endings, which
take effect with registry v0.9.3 (prepared, not released); X5 `9d0f3564`; X6 `7c5157d2`; X8
`c2e93e9c`, `68c7d06f`; X12 `558e58f4`; X13 `1132adf4`; X14 `4c763cee`; X17 `5bf67b0b`, `ba108ef3`,
`e8f88cc6`; X18 `0d4b91dd`; X20 `f7e2acdc`, `2c1b9bb7`; the run outputs' layout (P3-1 #6)
`c7f62a04`. Plans 1 and 2 hold the rest.

**Fixed by plan 1** ([one condition parser](../superpowers/plans/2026-12-21-one-condition-parser.md),
2026-12-22): X2 `78cd94d3`, `6ef2b733`, `2c273295`, `71287c86`, `0be5206a`, guarded by `dc721581`;
X16's building part: the goal's facts `ea6f0ce2`, port filling `bf87eb55`, emission `d005c9dd`,
calls as a structure `55357873`; X15's building part: measured-fact kinds `e1f37916`,
`28dbf658`, `d1477765`, routes and sized directives `a89a4133`. Still open: the other kinds in X15
(plan 2), the browser reading a whole number with `Number()` (needs the API to publish each fact
kind's wording), and the two "is this Claude" tests in X16 (plan 2).

**Fixed by plan 2** ([kinds as classes](../superpowers/plans/2026-12-21-kinds-as-classes.md),
2026-12-25): X7 run phases `f506cf18`, `b1b42583`; X15 runners `4d72c3f6`, data sources `f65af734`,
model dialects `6e5e6315`, providers `fa3a3e26`, purposes `8cc4f693`, forge pieces `07655a3a`,
report blocks `6cbeb60f`; X16's "is this Claude" test `6e5e6315`; X19 output files `1c2d56e2`,
input rules `aa12dac3`; X9 change kinds `35d154b2`; X10 tool words `42e625c6`; the browser guard
`tests/guards/test_browser_reads_kinds.py`. Still open: the browser reading a whole number with
`Number()`, and the learned-rules page reading conditions itself (plan 1's review).

**Not reached** by any agent: comeni-flow, mendel-authoring beyond `intent.py`, comeni-vendor,
`conversation.py` and `mcp.py`, the forge's proposals, Wiener's terminal and SSH session, most of
`tools/` and `ops/`. Agents reported spending about 88k tokens each (883k in all).

## 5. Maintainability

Run on 2026-12-27 with the `maintainability-audit` skill: four categories (operability, simplicity,
evolvability, tests), one sub-auditor each, nine findings checked by fresh verifiers and the other
five checked by hand afterwards. The full report is [audit-5-maintainability.md](audit-5-maintainability.md).
The pattern: the silent failures are at the edges where processes meet (API and worker, queue and
AI turn, compiler and launcher, saved file and server). The fixes are in three plans:
[A, broken behaviour](../superpowers/plans/2026-12-27-audit5-a-broken-behaviour.md),
[B, data and safety](../superpowers/plans/2026-12-27-audit5-b-data-and-safety.md) and
[C, a runtime per place to run](../superpowers/plans/2026-12-27-audit5-c-runtime-per-place.md).

Checked by hand, 2026-12-27: schema churn confirmed (the schema-11 commit touched 39 files; 30
hold the literal now); registry pins confirmed (the v0.9.2 bump hand-edited five fixture files);
one starter confirmed; the lab-id repetition confirmed (85 reads, 22 404s in `routes/runs.py`);
`decision_migration.py` is used only by its own legacy tool, safe to delete.

## What the audits have in common

- **Copies that are read back.** A view or a copy becomes a second source.
- **Names used as identity.** They repeat and change.
- **Each path has its own version of the same step.** One handles a case the others do not.
- **Tests check one side.** Each half works; nothing compares the two ends.
