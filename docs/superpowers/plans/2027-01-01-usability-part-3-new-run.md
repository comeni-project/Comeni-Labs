# Usability Part 3: New run lists problems once — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** New run (board row 05) names each problem once, in a *Problems* card with its fix; checks
with nothing to check wait instead of passing; no filler text about this computer.

**Architecture:** All in `frontend/src/analysis/run/Send.tsx` and `RunOn.tsx`. The checks already
hold each problem with its fix; the *Problems* card renders the failing ones, and a hovered problem
outlines its input in *What it reads*. A fourth check state, `wait`, is drawn grey.

**Tech Stack:** React 19, Vitest.

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 3.

## Global Constraints

- Plain wording; nothing invented; scientists keep the detail (each problem's own reason stays).
- Safety information stays: what a remote place copies, and a place that cannot read the data.
- Browser check at 1440×900 against board row 05.

## Review Focus

1. An analysis with nothing built: the one problem says so and links to Build. → Task 1 test.
2. A remote place chosen: *What happens* still says what is copied. → Task 2 test (existing RunOn tests).
3. Everything ready: no Problems card, the header says Ready. → Task 1 test.

---

### Task 1: The Problems card, and checks that wait

**Files:** Modify `frontend/src/analysis/run/Send.tsx`; Test `frontend/src/analysis/run/RunPage.test.tsx`

- [x] **Step 1: Failing tests:** with three inputs missing, a region `Problems` whose heading is
  `3 problems`, each item naming its input and its reason with a fix link (`Open Samples`,
  `Add a reference`); the header chip reads `3 problems`; no text `to fix first`; hovering the
  reads problem gives the `reads-reads` row `data-hovered="true"`; with no samples the files and
  samples checks have `data-state="wait"` and say `checked once samples are chosen`; with nothing
  missing there is no Problems region.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/RunPage.test.tsx`
- [x] **Step 3: Implement:** `State` gains `"wait"` (Mark draws a grey dash); the files check is
  `wait` when `files === 0`, the samples check when `kept_.length === 0`; the *To fix first* card
  becomes *Problems* (`{n} problem(s)`, one row a failing check: mark, input and reason, the fix as
  an outlined button); hover state keyed by the check's channel outlines the matching input row.
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(run): New run lists its problems once, with their fixes`

### Task 2: No filler about this computer; a quiet arrow when off

**Files:** Modify `frontend/src/analysis/run/RunOn.tsx`; Test `frontend/src/analysis/run/RunOn.test.tsx`

- [x] **Step 1: Failing tests:** for this computer with nothing copied or downloaded, `WhatHappens`
  renders nothing (no heading `What happens on this computer`); with cloud downloads it still says
  so; a remote place still shows `What is copied`; with the Run button disabled, the arrow button
  does not wear `bg-action-edge`.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/run/RunOn.test.tsx`
- [x] **Step 3: Implement:** drop the local facts list ("Every step runs here…", "Files on this
  computer are read where they are.", "Results go to this run's folder."); return null for a local
  place with no downloads and nothing refused; the arrow takes the disabled look when the run
  button is off (it still opens the place menu).
- [x] **Step 4: Run; expect PASS**; then the frontend suite and types.
- [x] **Step 5: Browser check** of New run at 1440×900 against row 05.
- [x] **Step 6: Commit** `feat(run): New run says nothing it need not, and its arrow rests when off`

## Done (2027-01-01)

Commits `305b6cc8`, and the next. Frontend 896 tests green; types clean; browser check of row 05.
Ruling: *What happens* is not removed but hidden when it has nothing to say for this computer — it
carries what a remote place copies and whether a place can read the data, which must stay. Deferred:
*What you will get* says "0 files, one per sample" before samples are chosen.
