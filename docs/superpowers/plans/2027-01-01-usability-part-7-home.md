# Usability Part 7: Home speaks in steps and runs — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Home (board row 10) says where each run is in plain words: places as "2 running" and
"2 queued", the queue as "Next to start" and "1 ahead", a running step by its tool rather than its
process name, and the queue or the progress on hover.

**Architecture:** `home/places.ts` owns place and queue words; `home/progress.ts` owns an
analysis's standing; Wiener's run graph nodes gain the step's `contract_id` (from the pipeline the
run used, in `wiener_core.graph`), so the browser names the tool as the canvas does. Hover cards
go on `StandingBar`.

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 7.

## Global Constraints

- Step and run, never task or job; no "1st, 2nd". Nothing invented: a tool's name is its contract's.
- Browser check of Home at 1440×900 against row 10.

## Rulings made while planning

- The step is named by its tool (`samtools faidx`), the canvas's tool line, not by Build's plain
  step name: Home's list reads no registry (it is kept fast on purpose), and the saved pipeline
  names no role. The process name stays only where no contract is known (a run drawn from its tasks).
- The place menus on click already exist (`Places.tsx`); only their words change.

---

### Task 1: Place and queue words

- [x] **Failing tests** (`home/places.test.ts`): a place with one running run says `1 running`;
  with two queued `2 queued`; with both `1 running · 2 queued`; `inQueue(1)` is `Next to start`,
  `inQueue(2)` is `1 ahead`, `inQueue(22)` is `21 ahead`.
- [x] **Implement** in `places.ts`; update callers' expectations.
- [x] **Commit** `feat(home): places and the queue in plain words`

### Task 2: A running step named by its tool

- [x] **Failing tests:** `packages/wiener-core/tests/test_graph.py` — a coloured node carries its
  step's `contract_id`; a recorded (inferred) node has none. `home/progress.test.ts` — a running
  run whose node has `contract_id: "nf-core/samtools/faidx@1.24"` reads `samtools faidx · 5 of 7
  steps done`; a failed one `Failed at samtools faidx · …`; with no contract, the process name.
- [x] **Implement:** `NodeRun.contract_id: str | None = None` set in `coloured()`; `make client`;
  one `toolOf(contractId)` in `frontend/src/build/tools.ts` (the canvas's line, reused there).
- [x] **Commit** `feat(home): a running step is named by its tool`

### Task 3: Hover for the queue and the progress

- [x] **Failing tests** (`home/Home.test.tsx`): hovering a running analysis's bar shows a card with
  `done`, `running`, `waiting` counts and the step it is on; hovering a queued analysis's bar shows
  its place's queue in order with this one marked.
- [x] **Implement** a hover card on `StandingBar` (`detail?: ReactNode`), filled by `Analyses`.
- [x] **Frontend suite, types, browser check of row 10.**
- [x] **Commit** `feat(home): the queue and the progress on hover`

## Done (2027-01-01)

Commits `94c8efe8..` on `feat/usability-redesign`. Frontend 921 tests green, types clean, Wiener graph
tests green; browser checks of Home at 1440×900 and 390×844.
Added on the way (board row 10, findings 8 and 17): a queued row says `Queued · 3 ahead` and is not
counted as running, with a Queued filter; Queued and Pinned chips show only when they have some, so
the header stays on one line; a run no analysis sent reads "A tool test" in a queue; on a phone the
places stack and the model notice wraps.
Rulings: a step is named by its tool (the list reads no registry); the queued row's words drop the
place (it did not fit the column) and the hover card names it.
Deferred: on a phone, search and New analysis sit on two rows, not one; New results' run numbers and
Activity's wording were not touched.
