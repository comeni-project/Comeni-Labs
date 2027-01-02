# Onboarding Part 2: tours — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Tour `how-comeni-works` walks a person through the example analysis in eight stops, drawn
by `GuideLayer` as the board's coach marks, and the setup card's *Take the tour* line ticks when it
is finished.

**Architecture:** A tour is data: an ordered list of guide stops in `ui/tours.ts`, beside `GUIDES`.
The tour's place lives in the address (`?tour=<id>&stop=<n>`), so Back, Next and a reload all
work. A stop's page may name `{example}` or `{exampleRun}`, filled from `/onboarding` and the runs
list. *Open the example* is a server route that opens `examples/rnaseq.yml` once and remembers
which analysis is the example.

**Tech Stack:** FastAPI (mendel-api), comeni-core settings, React 19 + react-router + Vitest.

**Spec:** `docs/superpowers/specs/2027-01-01-onboarding-design.md`

## Global Constraints

- Part 1 is in place: `GuideLayer` coach mark, `GUIDES`, `guideAddress`, `STEPS`, `useOnboarding`,
  `GET /onboarding` with `FactKey`, `FACTS`, settings `system.tours_finished`.
- Coach-mark anatomy (spec § Research): step segments and *n of N*; *Skip tour* quiet, left, absent
  on the last stop; *Back*; *Next*, or *Finish* on the last stop; a beacon and a *Try it* line on a
  stop that waits for an action.
- Copy is the board's final copy (below, per stop).
- The tour's place is in the address; nothing about a tour is kept in component state alone.
- Finishing writes the tour's id into `system.tours_finished`; skipping writes nothing.
- One registry: `TOURS` in `ui/tours.ts`. A stop is a `Guide` plus optional fields, never a new
  mechanism.

## Review Focus

1. **Reload in the middle of a tour** reopens the same stop. Test: Task 1, `a reload keeps the stop`.
2. **The example run does not exist** (Run the example not done, or Part 3 not built): stop 8 is
   skipped and stop 7 reads *Finish*. Test: Task 1, `a stop whose page cannot be filled is skipped`.
3. **The example analysis was deleted**: *Open the example* opens it again rather than sending the
   tour to a missing page. Test: Task 3, `a deleted example is opened again`.
4. **Leaving the tour's page by hand** (the rail, the back button): the coach mark goes away and the
   tour is not marked finished. Test: Task 1, `leaving the stop's page closes the tour`.
5. **Two finishes** (finish, then finish again after restarting): `system.tours_finished` holds the
   id once. Test: Task 1, `finishing twice keeps one entry`.

---

### Task 1: The tour engine

**Files:**
- Create: `frontend/src/ui/tours.ts`
- Modify: `frontend/src/ui/GuideLayer.tsx`, `frontend/src/ui/guides.ts`
- Test: `frontend/src/ui/Tours.test.tsx`

**Interfaces:**
- Consumes: `Guide`, `guideAddress`, `useWrite`, `useOnboarding` (for `tours_finished`, `example`).
- Produces:

```ts
export type Stop = Guide & { act?: { label: string }; tryIt?: string; next?: string };
//   page may hold {example} and {exampleRun}; act: the stop waits for a click on its target
export type Tour = { id: TourId; title: string; stops: Stop[] };
export const TOURS: Record<TourId, Tour>;
export function tourAddress(id: TourId, stop: number, context: TourContext): string | null;
//   null when the stop's page names a value the context lacks
export type TourContext = { example?: string; exampleRun?: string };
export function useTourContext(): TourContext;   // example from /onboarding, exampleRun: the
                                                 // example's latest run from the runs list
```

`GuideLayer` reads `?tour=` and `?stop=` as well as `?guide=`. In tour mode: step segments,
*n of N* over the reachable stops, *Skip tour*, *Back*, *Next*/*Finish*; a stop with `act` draws
a beacon on its target, shows `tryIt`, and goes to the next stop when the target is clicked (one
`click` listener on the target element, removed on stop change). Next on a stop whose successor
cannot be addressed skips to the one after; the last reachable stop says *Finish*. *Finish* appends
the id to `system.tours_finished` (comma-separated, once) and returns to `/`. If the current path
no longer matches the stop's page, the layer renders nothing and drops `tour`/`stop` from the
address.

- [x] **Step 1: Write the failing tests** — with a two-stop test tour injected into `TOURS`:
  `shows n of N, Skip tour, Back and Next`; `the last stop says Finish and has no Skip tour`;
  `Next goes to the next stop's page`; `a stop with act moves on when its target is clicked`;
  `a reload keeps the stop`; `a stop whose page cannot be filled is skipped`;
  `leaving the stop's page closes the tour`; `Finish writes the tour once` and
  `finishing twice keeps one entry` (useWrite called with `{key: "system.tours_finished",
  value: "how-comeni-works"}` both times).
- [x] **Step 2: Run** `cd frontend && npx vitest run src/ui/Tours.test.tsx` — FAIL, no module.
- [x] **Step 3: Implement** the types, `tourAddress`, `useTourContext` and the tour mode above.
- [x] **Step 4: Run** `npx vitest run src/ui && npx tsc -b` — PASS.
- [x] **Step 5: Commit** `feat(guides): tours, stop by stop, with their place in the address`

---

### Task 2: Targets, and addresses that open the right view

**Files:**
- Modify: `frontend/src/home/Analyses.tsx` (`data-guide="home.analyses"` on the list's section),
  `frontend/src/home/NewAnalysis.tsx` (`?new=1` opens the window; `data-guide="home.new-analysis"`
  on it), `frontend/src/data/Start.tsx` (`data-guide="data.folders"` on the Folders panel),
  `frontend/src/build/living/LivingCanvas.tsx` (`data-guide="build.canvas"` on the board;
  `data-guide={\`build.step.${id}\`}` on each step button),
  `frontend/src/build/living/LivingSurface.tsx` (`data-guide="build.step-panel"` on the Step
  panel; `?view=file&step=<id>` opens the Pipeline file at that step),
  `frontend/src/build/living/PipelineFile.tsx` (`data-guide="build.why"` on the selected step's
  `why:` line), `frontend/src/analysis/run/Overview.tsx` (`data-guide="run.overview"` around What
  it used and the column beside it), `frontend/src/analysis/run/Send.tsx`
  (`data-guide="run.problems"` on the Problems card).
- Test: the component tests beside each file.

- [x] **Step 1: Write the failing tests**: `?new=1 opens New analysis` (NewAnalysis.test.tsx);
  `?view=file&step=star_align opens the Pipeline file at star_align` (a LivingSurface test);
  one assertion per other file that its `data-guide` element renders.
- [x] **Step 2: Run** the touched test files — FAIL.
- [x] **Step 3: Implement** the attributes and the two address hooks (read once on mount with
  `useSearchParams`, then drop the parameter so later clicks behave as today).
- [x] **Step 4: Run** `npx vitest run src/home src/build src/analysis src/data && npx tsc -b` — PASS.
- [x] **Step 5: Commit** `feat: tour targets, and addresses that open New analysis and the Pipeline file`

---

### Task 3: *Open the example*

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/settings/catalogue.py` (SYSTEM:
  `EXAMPLE_ANALYSIS`, key `system.example_analysis`, text, default `""`, group `DETAILS`, label
  *Example analysis*, description *The analysis the tour opened from the example pipeline.*)
- Modify: `packages/mendel-api/src/mendel_api/services/onboarding.py`,
  `packages/mendel-api/src/mendel_api/routes/onboarding.py`
- Test: `packages/mendel-api/tests/test_onboarding.py`

**Interfaces:**
- Produces: `POST /onboarding/example` (`operation_id="openExample"`) → `{draft_id: str}`;
  `Onboarding.example: str | None`; `OwnAnalysis` leaves the example out;
  `FactKey.HOW_COMENI_WORKS = "toured_how_comeni_works"` answered from `system.tours_finished`.

`open_example()`: if `system.example_analysis` names a draft that still exists, return it;
otherwise `imported.open_file(<repo>/examples/rnaseq.yml text, name="Example: RNA-seq",
who=default_author())`, store its id, return it. The file is read from the path the image copies
(`COPY examples/ ./examples/`), found from the working directory as `drafts` finds its roots.

- [x] **Step 1: Write the failing tests**: `opening the example twice gives one analysis`;
  `a deleted example is opened again`; `the example is not your own analysis` (only the example
  exists → `own_analysis` False); `the tour fact reads finished tours`.
- [x] **Step 2: Run** the file on the fresh test databases — FAIL.
- [x] **Step 3: Implement**; name `("/api/onboarding/example", "post"): "openExample"` in
  `test_openapi.py`; refresh the served surface; `make client`.
- [x] **Step 4: Run** — PASS.
- [x] **Step 5: Commit** `feat(onboarding): open the example once, and leave it out of your own analyses`

---

### Task 4: Tour `how-comeni-works`, and the card's line 5

**Files:**
- Modify: `frontend/src/ui/tours.ts`, `frontend/src/onboarding/steps.ts`,
  `frontend/src/home/NewAnalysis.tsx` (the tour's *Open the example* button calls `openExample`
  and goes to stop 3)
- Test: `frontend/src/ui/Tours.test.tsx`, `frontend/src/onboarding/SetupCard.test.tsx`

Stops (board copy):

| n | page | target | title | body | extra |
|---|---|---|---|---|---|
| 1 | `/` | home.analyses | Your analyses | Each row is one analysis. It shows how far you've got and the latest run. The bar at the top shows what's running and queued on each place. | |
| 2 | `/?new=1` | home.new-analysis | Three ways to start | Describe what you want in words, start from a folder of data, or open a pipeline file. Describing needs a model. The tour continues with the example pipeline. | Next reads *Open the example* |
| 3 | `/a/{example}/data/folders` | data.folders | Choose the data | Tick the folders that hold your samples. Comeni matches the files to the pipeline's inputs. It reads them where they are. | |
| 4 | `/a/{example}/build` | build.canvas | The pipeline | Each box is a step. Lines show which files go from one step to the next. The legend at the bottom shows how settled each step is. | act on `build.step.star_align`, tryIt *Try it: click Align reads.* |
| 5 | `/a/{example}/build` | build.step-panel | One step | Here you see the tool, where its inputs come from, and its settings. If you swap the tool or change a setting, Comeni records it as your choice. | |
| 6 | `/a/{example}/build?view=file&step=star_align` | build.why | Why each choice | Every value in the pipeline file says who set it and why: a rule, you, or the AI. Here, a rule picked the aligner. Values the AI picked stay marked until someone reviews them. | |
| 7 | `/a/{example}/run` | run.problems | Before a run | Each problem has a button to fix it. The example has no data yet, so Comeni can download a small test dataset and run it here. | Part 3 adds *Run the example…* |
| 8 | `/a/{example}/run/{exampleRun}` | run.overview | Reading a run | This shows what each step used compared with this computer's cores and memory, and what the run produced. Steps, Outputs and Console are in the menu on the left. The report keeps every choice and its reason. | |

Card line 5: `tour` / *Take the tour* / *A walk through the example pipeline, from picking data to
reading a finished run.* / *Done when you finish it.* / fact `toured_how_comeni_works` / show
`{ to: tourAddress("how-comeni-works", 1, {}) }`, inserted before *Start your own analysis*.

- [x] **Step 1: Write the failing tests**: `the tour has eight stops in order` (titles); `stop 2's
  Next opens the example and goes to stop 3` (openExample mocked → `/a/ex1/data/folders?tour=…&stop=3`);
  `the card offers the tour and ticks it once finished`.
- [x] **Step 2: Run** — FAIL.
- [x] **Step 3: Implement.**
- [x] **Step 4: Walk it** in the browser at 1440×900: every stop against the board's frames; the
  guard from Part 1 extended so every stop's target exists (a template target such as
  `build.step.star_align` passes when a component renders `data-guide={\`build.step.${`).
  Prove the extended guard red by pointing a stop at `build.nowhere`.
- [x] **Step 5: Commit** `feat(onboarding): the tour of how Comeni works, and its line on the card`

---

### Task 5: Check and document

- [x] `code-health` on the branch diff; `make check` on the fresh databases; `npx vitest run && npx tsc -b`.
- [x] Guard ledger entry for the extended target guard; CHANGELOG lines (`mendel-api`
  `POST /onboarding/example`, `frontend` tours).
- [x] Tick steps, *Done* section with rulings and deferrals; `docs/notes/now.md`.

## Done (2027-01-02)

Tasks ran in the order 3, 1, 2, 4: the engine reads the example's id, which Task 3 adds. The
tour was walked on the dev stack at 1440×900; stops 1–7 draw on their targets, stop 8 waits for
a run (Part 3).

Rulings:
- A stop draws only once the tour's context has loaded, so the count and Finish/Next never
  flicker.
- The Pipeline file and the step are opened from the address by a small component inside
  `LivingSurface`, only within a router; it reads every new address, not only the first.
- `?new=1` was built in Part 1.
- The coach mark sits at `z-[60]`, above windows' backdrops.
- Stop 5's page picks its step (`?step=star_align`).
- Stops after *Open the example* count only if the example is all they lack.
- *Finish* navigates only when the write succeeds; write errors show on the card and the mark.
- The full `make check` runs once, after Part 4.
