# Usability Part 2: runs tell the truth — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A run's pages (Overview, Steps, Outputs, Console) never contradict themselves or the
record, and show what the run used the way board rows 01–04 draw it.

**Architecture:** Fix the demo seed first, so the pages are judged against whole runs. Then one
summary owner for a run's headline (`runSummary` in `analysis/run/model.ts`), one pure module for the
usage figures (`analysis/run/usage.ts`) under a new `Usage` panel that replaces `MachineCard`, a
`memory used` curve in `wiener_core.series`, and smaller changes to Steps, Outputs, Console and the
sidebar's Run entry.

**Tech Stack:** Python 3.12 + Pydantic (wiener-core, tools), React 19 + TanStack Query + Vitest.

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 2.

## Global Constraints

- Nothing invented on screen; every figure from a server answer; an absence says so in one sentence.
- Plain wording: step and run in the UI, never task or job (Nextflow's own log text is exempt).
- Charts: data marks `#009AA3`, context grey `#7D8483`, 2px lines, a dashed reference line labelled
  with its name and number, one scale per chart, crosshair and tooltip on every chart.
- Limits are the run's place's own: an AWS Batch run is never drawn against this computer.
- Pure packages do no I/O; `wiener_core.series` reads no clock.
- Tests on the `_fresh` databases: `make test TEST_MENDEL_URL=…mendel_fresh TEST_WIENER_URL=…wiener_fresh`.
- Browser check of each page at 1440×900 against board rows 01–04.

## Review Focus

1. A run still going: the timeline's open bars end at "now", the charts grow, the headline says
   "running", figures say "so far". → Task 5 test `usage of an open run`.
2. A run with no resource record (old run, `reported_resources` false): the panel says "This run
   recorded no use of its place." and draws no empty axes. → Task 5 test.
3. A run on AWS Batch: no limit line, figures without "of 20". → Task 4 test.
4. A failed run: headline "Failed · 5 of 7 steps", the failed step first in Worth a look, Steps opens
   on it. → Task 3 and Task 7 tests.
5. A run whose record lacks some declared steps: the headline counts declared steps and says how
   many ran, never "Done" beside "2 of 7" without saying the rest did not run. → Task 3 test.

---

### Task 1: The demo seed writes whole runs

**Files:**
- Modify: `tools/seed_demo.py:140-213` (`demo_runs`)
- Test: `tests/tools/test_seed_demo.py` (create if absent; follow `tests/README.md`)

**Interfaces:**
- Produces: `demo_runs(draft_id, artifact_id, steps, running=False, samples=("sample_01","sample_02","sample_03"), cores=20, memory_gb=32) -> dict`.

- [x] **Step 1: Write the failing tests** (pure, no database):
  - `test_a_finished_demo_run_reaches_every_step`: for each finished run, the set of `process` in
    `process_completed` events equals the steps' processes.
  - `test_per_sample_steps_run_once_per_sample`: a step marked per-sample in `steps` (its
    `per_sample` flag as `steps_of` returns it) has one task per sample, tagged with the sample name;
    other steps have one task with no sample tag.
  - `test_reservations_never_exceed_the_place`: at every instant, the sum of `cpus` of running tasks
    ≤ `cores` and of `memory_bytes` ≤ `memory_gb` GiB.
  - `test_peak_memory_stays_under_what_was_asked`: every trace's `peak_rss_bytes` ≤ `memory_bytes`.
- [x] **Step 2: Run; expect FAIL.** `uv run pytest tests/tools/test_seed_demo.py -v`
- [x] **Step 3: Rewrite `demo_runs`:** schedule tasks in step order; start a task when its inputs'
  step is done and the place has room (a simple list scheduler over `cores`/`memory_gb`); the last
  finished run still fails on its last task. Keep events folded by Wiener, never a stated phase.
- [x] **Step 4: Run; expect PASS.** Also `uv run pytest packages/wiener-api/tests/test_demo.py`.
- [x] **Step 5: Reseed the dev stack** only with the operator's go (it writes to the live stack's
  databases); otherwise note it for the browser check.
- [x] **Step 6: Commit** `fix(demo): seeded runs are whole runs, within their place`

### Task 2: `memory used` in the run's series

**Files:**
- Modify: `packages/wiener-core/src/wiener_core/series.py:160-190`
- Test: `packages/wiener-core/tests/test_series.py`

**Interfaces:**
- Produces: a `Curve(name="memory used", kind=Kind.DERIVED, unit="bytes")`: at each bin, the sum of
  `peak_rss_bytes` of attempts running then; present only when every attempt that finished reported
  `peak_rss_bytes`.

- [x] **Step 1: Write the failing tests:** `test_memory_used_sums_peaks_of_running_attempts` (two
  overlapping attempts, 2 GiB and 3 GiB peaks → 5 GiB in the overlap bin, 2 GiB before it);
  `test_no_memory_used_curve_without_peaks` (one attempt lacking `peak_rss_bytes` → no curve).
- [x] **Step 2: Run; expect FAIL.** `uv run pytest packages/wiener-core/tests/test_series.py -v`
- [x] **Step 3: Implement** beside `memory reserved`, reusing the binning `cpu used` uses.
- [x] **Step 4: Run; expect PASS**, then `make client` to regenerate types if the schema changed.
- [x] **Step 5: Commit** `feat(wiener-core): the series carries memory used`

### Task 3: One headline for a run

**Files:**
- Modify: `frontend/src/analysis/run/model.ts`
- Modify: `frontend/src/analysis/run/Overview.tsx:60-100`, `frontend/src/analysis/run/RunPage.tsx`
- Test: `frontend/src/analysis/run/runSummary.test.ts` (create)

**Interfaces:**
- Produces: `runSummary(nodes: RunNode[], declared: number, state: RunState, where: string): { chip: "Done" | "Running" | "Failed" | "Stopped" | "Lost"; line: string }`.

- [x] **Step 1: Write the failing tests:**
  - done, 7 of 7 nodes complete, 24 min 27 s, "this computer" → line `7 of 7 steps · no failures · 24 min 27 s on this computer`.
  - running, 5 of 7 → chip `Running`, line starts `5 of 7 steps ·`.
  - failed with one failure → chip `Failed`, line contains `1 failed`.
  - done but only 2 of 7 declared steps in the record → line `2 of 7 steps ran · 5 did not run · …`.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/runSummary.test.ts`
- [x] **Step 3: Implement** `runSummary`; the run header (RunPage) shows `chip` and `line`; delete the
  "How far it has got" section's separate counting in `Overview.tsx` (the sample-progress bar stays
  only while running).
- [x] **Step 4: Run; expect PASS**; `npx vitest run src/analysis/run` green.
- [x] **Step 5: Commit** `feat(run): one headline for a run, from its steps`

### Task 4: Usage figures, pure

**Files:**
- Create: `frontend/src/analysis/run/usage.ts`, `frontend/src/analysis/run/usage.test.ts`

**Interfaces:**
- Consumes: `Series` (`Overview.tsx` type, move it to `model.ts`), `TimelineData`, `ProcessRow`.
- Produces:
  - `type Limits = { cores: number; memoryBytes: number } | null` and
    `limitsOf(runner: string, machine: Machine | undefined): Limits` — `local` → the machine's; any other runner → `null`.
  - `figures(series, rows, limits): { peakCores: number; peakMemory: number; coreHours: number; longest: { process: string; ms: number } | null }`.
  - `overLimit(series, limits): { from_ms: number; to_ms: number }[]` — spans where `memory reserved` exceeds `limits.memoryBytes`.
  - `at(series, timeline, t_ms): { cores: { used: number; reserved: number }; memory: { used: number; reserved: number }; steps: string[] }`.

- [x] **Step 1: Write the failing tests** with a hand-built series and timeline: peak cores is the max
  of `cpu used`; core-hours is the area under `cpu used` in hours; `limitsOf("awsbatch", m)` is
  `null`; `overLimit` returns the one span over 32 GiB; `at` at a time inside two bars lists both
  processes; `usage of an open run` uses `to_ms` of the open series.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/usage.test.ts`
- [x] **Step 3: Implement.**
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(run): usage figures from the series, one module`

### Task 5: The *What it used* panel

**Files:**
- Create: `frontend/src/analysis/run/Usage.tsx`, `frontend/src/analysis/run/Usage.test.tsx`
- Modify: `frontend/src/analysis/run/Overview.tsx` (replace `MachineCard` and `Spark` use; Home keeps
  importing `seriesQuery`/`lastOf`, move them to `usage.ts`)
- Modify: `frontend/src/tokens.css` (add `--data: #009AA3; --data-context: #7D8483`)

**Interfaces:**
- Consumes: Task 4's functions; `/runs/{id}/series`, `/runs/{id}/timeline`, `/runs/{id}/overview`.
- Produces: `Usage({ runId, live, runner, nameOf }: {...})`.

Layout as board row 01: header with legend (used, waiting, reserved, limit); four figures; the
timeline (one row a step in declared order, one bar per attempt, queue wait pale then run solid,
label `3m 15s · 2.1 GB` after the row's last bar, before its first bar when it ends past 78%); Cores
and Memory charts (y ticks 0/mid/top, used line + 12% wash, reserved grey line, limit dashed with
`this computer, 20 cores`, reserved over limit shaded above the line); shared x axis in minutes;
crosshair over all three, bars not running at the pointer at 25% opacity, a card with time, steps
running, and a used/reserved table.

- [x] **Step 1: Write the failing tests:** renders four figures with values from a stubbed series;
  the timeline has one row per lane with the step's name; hovering (fireEvent.mouseMove on the plot
  at 50%) shows a card whose steps match `at()`; with `runner="awsbatch"` there is no text
  `this computer`; with an empty series the panel says `This run recorded no use of its place.`
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/Usage.test.tsx`
- [x] **Step 3: Implement** with inline SVG (no chart library), widths in percent of the plot.
- [x] **Step 4: Run; expect PASS**; whole run folder and `src/home` green (Home uses `seriesQuery`).
- [x] **Step 5: Commit** `feat(run): What it used, one time axis for steps, cores and memory`

### Task 6: Overview layout, step hover card, Results column

**Files:**
- Modify: `frontend/src/analysis/run/Overview.tsx`, `frontend/src/analysis/run/RunCanvas.tsx`
- Test: `frontend/src/analysis/run/RunPage.test.tsx`

**Interfaces:**
- Consumes: `Usage` (Task 5), `overAsked` (existing), `overLimit` (Task 4).
- Produces: `RunCanvas` prop `onHover?: (step: string | null, at: DOMRect | null) => void`.

Layout: the canvas full width, fitted to the pipeline's height; under it `Usage` beside a 250px
Results column: "This run published no files." / the files (from `/runs/{id}/results`), "This
pipeline publishes" with its outputs, then *Worth a look* (failed, retried, over-asked memory, and
reserved over limit). Hovering a step shows a card: name, tool, `n of n done, none retried`, time,
`peak of asked GB`, `used of asked cores`, "Click to open in Steps".

- [x] **Step 1: Write the failing tests** in RunPage.test: the canvas region spans the page width
  (no sibling column beside it); `Results` says `This run published no files.` when results are
  `published: true, files: []`; hovering the Align reads node shows `2.1 of 4 GB asked`.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/RunPage.test.tsx`
- [x] **Step 3: Implement**; delete `ResultsSoFar`'s duplicate progress list.
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(run): the overview as the board draws it`

### Task 7: Steps: pick on the canvas, a summary, a trace table

**Files:**
- Modify: `frontend/src/analysis/run/Steps.tsx`
- Test: `frontend/src/analysis/run/Steps.test.tsx`

- [x] **Step 1: Write the failing tests:** clicking a node on the canvas shows its name as the table's
  heading; the summary strip shows `Samples 2 of 2 done`, `Longest`, `Cores used, of asked`,
  `Peak memory, of asked`, `Read · written` from the overview row; the table columns are Sample,
  Status, Attempt, Waited, Ran for, Cores used, Peak memory (RSS), Exit, Log; a memory cell shows one
  number (`5.4 GB`) with the asked amount in its title; a failed run opens on the failed step.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/Steps.test.tsx`
- [x] **Step 3: Implement:** the graph/timeline tabs go (the overview carries the timeline); the
  canvas selects; `StepTasks` gains the strip and columns.
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(run): Steps picks on the canvas, with a trace-style table`

### Task 8: Outputs says which absence it is

**Files:**
- Modify: `frontend/src/analysis/run/Outputs.tsx:110-120,192`
- Test: `frontend/src/analysis/run/Outputs.test.tsx`

- [x] **Step 1: Write the failing tests:** finished run, `files: []`, `published: true` → `Run 4
  published no files.` then `This pipeline publishes` and `Gene counts matrix` / `counts.matrix`;
  live run → `Nothing published yet.`; `published: false` → today's sentence for a pipeline that
  predates publishing, unchanged.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/Outputs.test.tsx`
- [x] **Step 3: Implement** from the run's pipeline outputs (`/runs/{id}/pipeline`).
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(run): Outputs says whether the run is over and what it publishes`

### Task 9: Console: the shell opens when asked; its errors fixed

**Files:**
- Modify: `frontend/src/analysis/run/ConsolePage.tsx:100-140`, `frontend/src/analysis/run/Terminal.tsx`
- Test: create `frontend/src/analysis/run/ConsolePage.test.tsx`

- [x] **Step 1: Write the failing tests:** on load there is a button `Open a shell` and no element
  labelled `Shell in the run's folder`; clicking it mounts the shell; the bar reads `Shell in
  runs/<id8> · full access to this computer`; the Assistant is not open on load when no model is
  set.
- [x] **Step 2: Reproduce** the xterm `dimensions` error (Terminal mounted while hidden) and the
  `terminal/commands` 404 in the browser console; write down the cause in the commit message.
- [x] **Step 3: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/ConsolePage.test.tsx`
- [x] **Step 4: Implement:** mount the shell only when opened; fit the terminal after it is visible;
  ask for commands only when the commands list opens, and handle a 404 as "no commands".
- [x] **Step 5: Run; expect PASS.**
- [x] **Step 6: Commit** `fix(run): the console's shell opens on request, without errors`

### Task 10: The Run entry opens the live run; no endless loading

**Files:**
- Modify: `frontend/src/app/rail/AnalysisSlot.tsx:41-62`, `frontend/src/home/Analyses.tsx`,
  `frontend/src/analysis/run/RunPage.tsx:140-160`
- Test: `frontend/src/app/rail/Rail.test.tsx`, `frontend/src/home/Home.test.tsx`, `frontend/src/analysis/run/RunPage.test.tsx`

- [x] **Step 1: Write the failing tests:** the Run entry links to the live run when one runs, else the
  latest, else New run; its subtitle names the run being viewed; a running analysis's row on Home
  opens `/a/<id>/run/<live run>`; a `keep` answer of 422 shows its message instead of `Reading the run…`;
  Cancel is a button labelled `Cancel run`; Delete is inside the ⋯ menu.
- [x] **Step 2: Run; expect FAIL.**
  `cd frontend && npx vitest run src/app/rail src/home/Home.test.tsx src/analysis/run/RunPage.test.tsx`
- [x] **Step 3: Implement.**
- [x] **Step 4: Run; expect PASS**; then `cd frontend && npx vitest run && npx tsc -b`, and
  `make check TEST_MENDEL_URL=…mendel_fresh TEST_WIENER_URL=…wiener_fresh`.
- [x] **Step 5: Browser check** rows 01–04 at 1440×900 (the seeded run after Task 1's reseed), with
  screenshots; compare with the board; fix differences before the commit.
- [x] **Step 6: Commit** `feat(run): the Run entry and Home open the live run`

## Done (2027-01-01)

Commits `67f2ebf4..` on `feat/usability-redesign`. `make check` (fresh test databases): 5,352 passed,
two housekeeping failures fixed after (the generated architecture, `now.md` over budget); frontend
suite and types green. Browser check of rows 01–04 on a demo run: no page errors.

Deviations (each in the ledger as a ruling):
- **Task 2 not built.** `wiener_core.series` deliberately has no summed peak-memory curve (a sum of
  peaks describes an instant that never happened). Memory draws what was reserved and each
  attempt's own peak; the figure is the most memory one step used.
- **No "waiting" segment or column**: Wiener's bars and tasks carry no submit time.
- **Task 1 step 5 not done**: reseeding the live stack waits for the operator's go.
- Outputs says "This run", not "Run 4"; the run hover figures go into the canvas's one hover card.
- Found on the way: New run read "Reading the run…" for ever when keeping failed (fixed, tested);
  the console's `dimensions` error came from React's double mount (fixed, checked in the browser).

Deferred: a measuring step reads "Measure a fact" (wording, Part 7); the over-limit item's See
links to the overview; the pipeline draws small in the 420px band; a log that cannot be read leaves
the Nextflow pane blank.
