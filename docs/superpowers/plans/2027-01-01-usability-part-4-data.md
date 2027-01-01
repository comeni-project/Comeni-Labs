# Usability Part 4: Data — tick, see, drop — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Picking data (board row 06) has a tick box on every folder that leads to files, a drop
area that ticks a dropped folder where it lies, and a searchable list of data types; no filler.

**Architecture:** All in `frontend/src/analysis/data/Start.tsx` (and the header line in
`DataPage.tsx`). A tick still means *read this folder's own files*, as the server reads it; a
folder that holds only subfolders gets a tick box that ticks each subfolder with files. The drop
area reuses `useDropZone` and `POST /api/data/locate` (as New analysis does).

**Tech Stack:** React 19, TanStack Query, Vitest.

**Spec:** `docs/superpowers/specs/2027-01-01-usability-redesign-design.md`, Part 4.

## Global Constraints

- Files are read in place; a drop is a lookup by names and sizes, never an upload.
- Nothing invented: folder size and modified date are not in the listing, so they are not shown
  (ruling below); files keep their size.
- Plain wording, no page-top sentence, no "later" features.

## Rulings made while planning

- Folder size and modified columns are left out: `FolderListing` has neither, and a folder's total
  size needs a tree walk on every listing. Cost: less than the board drew.
- A parent tick does not make the server read subfolders (that would change what a tick reads); it
  ticks the subfolders that hold files, which the footer then counts.

## Review Focus

1. A dropped folder not under the data folder: one line says so, nothing is ticked. → Task 2 test.
2. A drop of a folder found in two places: both shown, neither ticked until chosen. → Task 2 test.
3. A type search with no match: "No type matches". → Task 3 test.

---

### Task 1: A tick box on every folder that leads to files; no filler

- [x] **Step 1: Failing tests** (Start.test): a root folder with no files of its own and two
  subfolders has a checkbox `Use data and the folders in it`; ticking it ticks `reads` and
  `reference` (their checkboxes checked, the footer says `2 folders`); the Folders panel says
  `in /d` for a single root; the footer with nothing ticked says `Nothing ticked yet`; there is no
  panel `Elsewhere`; DataPage while picking shows no sentence under the title.
- [x] **Step 2: Run; expect FAIL.** `cd frontend && npx vitest run src/analysis/data`
- [x] **Step 3: Implement.** The parent box lists the folder (`tree(path)`) and flips every child
  with files: checked when all are chosen, mixed (`aria-checked="mixed"`) when some.
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(data): every folder that leads to files can be ticked`

### Task 2: Drop a folder to tick it where it lies

- [x] **Step 1: Failing tests:** dropping (a `drop` event with a `dataTransfer` the test builds) a
  folder `reads` that locate finds at `/d/reads` ticks it; one found nowhere says
  `reads is not in the data folder.`; one found in two places lists both with a button each;
  dragging over the area gives it `data-over="true"` and the words `Let go to tick where it is`.
- [x] **Step 2: Run; expect FAIL.**
- [x] **Step 3: Implement** with `useDropZone` and `post("/data/locate", { items })`.
- [x] **Step 4: Run; expect PASS.**
- [x] **Step 5: Commit** `feat(data): drop a folder to tick it where it lies`

### Task 3: Data types, searchable

- [x] **Step 1: Failing tests:** a panel `Data types` with a search box; with more than six types,
  six show and `n more, narrow the search`; typing `.gtf` leaves the annotation type; a search with
  no match says `No type matches`; the panel `What Comeni reads` is gone.
- [x] **Step 2: Run; expect FAIL.**
- [x] **Step 3: Implement** from `/data/readers` (name, extensions, measures) and
  `/data/reference-types`, one list, searched over name, id and extensions.
- [x] **Step 4: Run; expect PASS**; frontend suite and types.
- [x] **Step 5: Browser check** of Data (picking) at 1440×900 against row 06.
- [x] **Step 6: Commit** `feat(data): data types as a search`

## Done (2027-01-01)

Commits `198eddae..` on `feat/usability-redesign`. Frontend 913 tests green, types clean, lint adds no
finding; browser check of row 06 (the dev data folder is empty, so the layout, drop area and types
were checked; ticking is covered by tests).
Deviations: folder size and modified are not shown (rulings above); `cannotFind` is exported from
`home/useStartFromData.ts` so the drop area says the same sentence as New analysis.
Found: the Vite dev server kept a stale `GuideLayer.tsx` after an edit (a tooling hiccup, not code);
touching the file reloaded it. Deferred: the green "Used by this pipeline" strip shows zeros before
anything is read (it should be neutral then).
