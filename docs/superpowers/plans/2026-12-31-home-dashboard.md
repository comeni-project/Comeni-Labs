# Home dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Home with analyses becomes mix H: logo in the rail, one strip of places with cards, a list
with progress bars and a menu, and a right column that is the overview or the selected analysis.

**Architecture:** Frontend only. Every number comes from routes that exist: `/pipeline/drafts`,
`/api/runs`, `/api/runs/{id}/graph|series`, `/api/wiener/runners`, `/data/machine`, `/settings`,
`/pipeline/drafts/{id}/artifact` + `/pipeline/drawing`, `PUT|DELETE /pipeline/drafts/{id}`.

**Tech Stack:** React, TanStack Query, Tailwind tokens, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-31-home-dashboard-design.md`

## Global Constraints

- Plain wording: one short sentence, no lists of three, colons, semicolons or brackets on screen.
- Words say *run* and *step*, never *job* or *task*.
- Colours from `tokens.css` only; amber (`measured`) means needs you, nothing else.
- No switch on a runner's kind name: this computer is the runner with `remote: false`.
- Replaced code is deleted: `Machine.tsx`, `RunningNow`, the card grid.

## Review Focus

- A run whose `runner` names a place that was removed: it still shows, under its own name, grey.
- Wiener away: the list and overview still show, the strip says the run service did not answer.
- An analysis never built, or built but not kept: the preview says so and offers Open in Build.
- Deleting the selected analysis: selection clears, overview returns.
- Rename to an empty name: refused in place, nothing sent.

---

### Task 1: one menu for the app
- [x] Move `build/living/StepMenu.tsx` to `ui/Menu.tsx` as `Menu`, `MenuItem` gains `hint?: string`
      shown right-aligned. Update `LivingCanvas` and `LivingSurface` imports. Builder tests stay green.

### Task 2: logo in the rail
- [x] Test in `Rail.test.tsx`: expanded rail has a link "Comeni Labs home" with the wordmark;
      collapsed shows the lens. Implement with `Wordmark` and `Lens` from `app/brand/Logo`.

### Task 3: where an analysis stands, in one bar
- [x] Tests in `progress.test.ts` for `standing(d, run, nodes, kinds)` →
      `{ parts: {done, now, ask, failed, todo}, words }`: done run *Done · 5 steps*; live run with
      nodes *Mutect2 · step 15 of 38*; failed *Failed at scanpy · step 2 of 3*; open choices
      *Kraken2 needs 2 answers* becomes *2 choices to review*; built not run *Ready to run · 3 steps*;
      no steps *Not built yet*. `usePins()` in `home/pins.ts`, kept by this browser.

### Task 4: places
- [x] `home/places.ts`: `placesOf(runners, runs, kinds)` → one place per runner plus any runner
      a run names that is gone; `{name, label, here, live, waiting, dot}`; words *1 run*,
      *2 runs waiting*, *Idle*. Tests.
- [x] `home/useMachine.ts`: polls `/data/machine` every 3 s, keeps ten minutes of samples.
- [x] `home/Places.tsx`: the strip, each place a button with `aria-expanded`; card on hover,
      click or focus, Esc closes. Card measures: rings for this computer, CPU and memory your runs
      use from the live runs' series, steps running now from their graphs. Runs with Watch.
- [x] Delete `Machine.tsx` and `RunningNow`.

### Task 5: the list
- [x] `home/Analyses.tsx` rewritten: filters with counts, Pinned group, rows with bar and words,
      selection by click or Enter, `⋯` and right-click and Shift+F10 open `Menu`. Actions: Open,
      Open in Build, Run again, Rename (inline field, Enter saves via PUT, empty refused),
      Pin / Unpin, Download pipeline, Delete (confirm, DELETE, invalidates drafts).
      Tests for filters, menu items and rename refusal.

### Task 6: the right column
- [x] `home/Overview.tsx`: Needs you (reasons kept from `Bands.tsx`, which is removed), New results,
      Updates, Activity, with the empty rules. Tests for each empty state.
- [x] `home/Preview.tsx`: facts, map (`RunCanvas` for the latest run, else the kept file drawn with
      `LivingCanvas`), actions. Esc clears.

### Task 7: Home and phone
- [x] `Home.tsx` lays out strip, bar, list and column; under 900 px the column moves above the list
      and the strip scrolls sideways. Update `Home.test.tsx`.
- [x] Browser check in dark, light and 390 px against the H boards. `make check` green. Commit.

## Deviations

- The builder's menu test stayed in `build/living/StepMenu.test.tsx`: it exercises the menu on
  the canvas. Only the component moved.
- The run page's `Spark` chart moved to `ui/Spark.tsx`, and graph and series queries got one owner
  (`graphQuery` in `useRuns.ts`, `seriesQuery` in `Overview.tsx`), so Home reads the same cache.
- `drawn(frame, samples)` in `RunCanvas.tsx` maps a drawing to the canvas for the run page and Home.
- Disk free is a number, not a ring: the machine reports free space, not the disk's size.
- Remote places show what their live runs *hold* (reserved CPUs and memory), the series' own
  curves. What they use arrives per task, after each ends.
- *All runs* was dropped from the strip: `/runs` has no page.
- *Needs you* and the rest of the overview are two grid areas, so on a phone *Needs you* goes above
  the list and the rest after it, without drawing anything twice.
- The local runner's label is *This computer* at its owner (`wiener_api/runners/local.py`); the
  run page reads the runner's label rather than typing its own.
- A run with no analysis (a Forge test) is *A tool test* in a place's card: Home never names a tool.
