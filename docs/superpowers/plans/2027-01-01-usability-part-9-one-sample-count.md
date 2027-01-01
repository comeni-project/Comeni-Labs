# Usability Part 9: one sample count — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A run's samples are its own record's, never the analysis's as it is now (findings 2, 19).

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 9.

## What the check found

On the dev stack Home, the sidebar, Data and Build agree (each reads `/data/{draft}` or the list's
summary of it). The disagreement is the run page: a run that kept no record of its data (before
0.0.5, or a seeded run) borrowed the analysis's samples as they are now, so a run that ran three
samples could read "0 samples", and its banner said so confusingly.

## Ruling

Such a run's samples are named from its own record: the samples its steps ran on (the tags of its
tasks). The banner says that in one line. The analysis's current data is no longer read for a run.

### Task 1: A run with no data record names the samples its steps ran

- [x] **Failing test** (`analysis/run/RunOwnRecord.test.tsx`): with no manifest and tasks tagged
  `WT_REP1`, `RAP1`, `WT_REP1` (and one untagged), the run's samples are `RAP1`, `WT_REP1`, and
  `/data/d1` is never asked. (`RunPage.test.tsx`): the banner reads `This run kept no record of its
  data; its samples are named as its steps recorded them.`
- [x] **Implement** in `useRunData` (tags from `/runs/{id}/tasks?limit=500`, distinct, sorted) and
  the banner in `RunPage.tsx`.
- [x] **Commit** `fix(run): a run's samples are its own, never the analysis's now`

## Done (2027-01-01)

Frontend 927 tests green, types clean. The analysis id left `useRunData`, `RunCanvas`, `Overview`,
`Steps` and the console's failure hook, which no longer read the analysis's data.
