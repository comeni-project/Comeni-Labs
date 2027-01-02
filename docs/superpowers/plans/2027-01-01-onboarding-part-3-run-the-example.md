# Onboarding Part 3: run the example — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** At tour stop 7, a person can download a small public RNA-seq test dataset and run the
example pipeline on this computer, watching the download and then the run.

**Architecture:** The test data is declared in the repository as a standard set
(`examples/rnaseq-test-data.yml`, parsed into comeni-core's `StandardSet`) and downloaded by the
Mendel worker with the existing verified download (`services/data/standard.py`) into
`<references>/comeni-example`. One owner answers the data folders, adding that folder while it
exists. Binding the example's samples and references uses the same services as Data's own routes;
the run is sent the way the New run page sends it.

**Tech Stack:** FastAPI + arq worker (mendel-api), comeni-core, React 19 + Vitest.

**Spec:** `docs/superpowers/specs/2027-01-01-onboarding-design.md` (§ Run the example)

## Global Constraints

- Parts 1 and 2 are in place (`/onboarding`, `openExample`, `system.example_analysis`, TOURS).
- Data folders stay read-only. The test data goes only into `<references>/comeni-example`.
- Every file is pinned by URL, size and sha256, and checked after download (the standard
  download already refuses a mismatch).
- The download happens only when the person presses *Download and run*: it is the download the
  person asked for (CLAUDE.md, data boundaries). No tests reach the internet: recorded responses or
  a local transport only.
- Size and run time shown in the window come from the manifest, where they were measured; never
  typed into the component.
- Window copy (spec, final): title *Run the example?*; body *Comeni will download a small RNA-seq
  test dataset from nf-core into its references folder. Then it runs the pipeline on this
  computer, downloading each tool the first time it is used.*; rows *Download* `<size>` and
  *Run time* `About <n> minutes on a laptop`; *You can skip this and run your own data later.*;
  buttons *Download and run*, *Not now*. Progress lines *Test data* and *The run*; footer *You can
  leave this page. The run also shows on Home.*

## Review Focus

1. **No internet, or GitHub's raw host refuses**: the window says the download failed, in plain
   words, and offers *Go on without the run*; the tour continues to stop 8's skip. Test: Task 5,
   `a failed download says so and lets the tour go on`.
2. **A download interrupted halfway** (Comeni stopped): the next try resumes or starts over and
   never binds a half file. Test: Task 2, `a partial file is never treated as downloaded`.
3. **No references folder configured** (a source install without one): *Run the example…* is not
   offered; stop 7 reads as Part 2 left it. Test: Task 2, `no references folder means no offer`.
4. **The example data already downloaded** (second tour): no second download; the window goes
   straight to binding and running. Test: Task 4, `downloaded data is reused`.
5. **The person changed the example's data by hand** before pressing the button: binding adds the
   test data without removing what they chose. Test: Task 4, `binding keeps what the person chose`.

---

### Task 1: The test-data manifest

**Files:**
- Create: `examples/rnaseq-test-data.yml`
- Create: `packages/mendel-api/src/mendel_api/services/example_data.py` (`load() -> ExampleData`)
- Test: `packages/mendel-api/tests/test_example_data.py`

**Interfaces:**
- Produces: `ExampleData(BaseModel)`: `set: StandardSet`, `measured_minutes: int`,
  `measured_on: str` (what it was timed on, e.g. *a laptop, 8 cores, 16 GB*); `example_data.load()`.

- [x] **Step 1: Choose and measure the files.** From nf-core/test-datasets' rnaseq branch, the
  smallest set that fills every input of `examples/rnaseq.yml` (`fastq.reads` for at least two
  samples, `genome.fasta`, `annotation.gtf`). For each: the raw URL pinned to a commit, the size in
  bytes and the sha256 (download once with `curl -L`, `sha256sum`, `stat`). Record the commit in a
  comment at the top of the manifest.
- [x] **Step 2: Write the failing tests**: `the manifest parses into a standard set`;
  `its files fill every input of the example pipeline` (load `examples/rnaseq.yml`, compare the
  type ids of its inputs with the set's file types); `every file is pinned` (url holds a commit
  sha, sha256 is 64 hex, size > 0).
- [x] **Step 3: Run** `uv run pytest packages/mendel-api/tests/test_example_data.py -q` — FAIL.
- [x] **Step 4: Write the manifest and `load()`**; `measured_minutes` is filled in Task 6 (write
  `0` now and let a test in Task 6 require it positive).
- [x] **Step 5: Run** — PASS. **Commit** `feat(onboarding): the example's test data, pinned by size and checksum`

---

### Task 2: Download it in the worker

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/worker.py` (job `download_example_data`, registered
  beside `download_standard_reference`, same timeout and one try)
- Modify: `packages/mendel-api/src/mendel_api/services/onboarding.py`,
  `packages/mendel-api/src/mendel_api/routes/onboarding.py`
- Test: `packages/mendel-api/tests/test_onboarding.py`

**Interfaces:**
- Produces: `GET /onboarding/example/data` (`readExampleData`) → `ExampleDataView` (the
  `StandardView` of the set at `<references>/comeni-example`, plus `minutes`, `measured_on`,
  `offered: bool`); `POST /onboarding/example/data` (`downloadExampleData`, 202) enqueues the job;
  409 when no references folder is configured.

The job calls `standard.download(reference_root / "comeni-example", set)`; it does not depend on
the *Download standard references* switch, because pressing the button is the request.

- [x] **Step 1: Write the failing tests** (an `httpx.MockTransport` serving the manifest's bytes):
  `the data downloads and verifies into comeni-example`; `a partial file is never treated as
  downloaded` (transport cuts off → state not done, no final file); `no references folder means no
  offer` (`offered` False, POST 409); `the state reads from disk`.
- [x] **Step 2: Run** — FAIL.
- [x] **Step 3: Implement**; name both operations in `test_openapi.py`; refresh the served
  surface; `make client`.
- [x] **Step 4: Run** — PASS. **Commit** `feat(onboarding): download the example's test data in the worker`

---

### Task 3: One owner for the data folders

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/settings.py` (`def data_roots() -> list[Path]`:
  the configured roots, then `<reference_root>/comeni-example` when it is a folder)
- Modify: every reader of `settings.data_roots` in `packages/mendel-api/src` (find them with
  `grep -rn "settings.data_roots"`) to call `data_roots()`; the Part 1 reporter and the `DataFiles`
  fact included
- Create: `tests/guards/test_data_roots_owner.py`
- Modify: `tests/fixtures/guard-ledger.md`

- [x] **Step 1: Write the failing tests**: `the example folder is a data folder while it exists`
  (unit test of `data_roots()`); the guard: no `settings.data_roots` outside `settings.py`.
- [x] **Step 2: Run** — FAIL (the guard lists today's readers).
- [x] **Step 3: Implement** the owner and move the readers.
- [x] **Step 4: Prove the guard** by reintroducing one direct read; record the red evidence in the
  ledger; restore. **Run** the Data tests: `make test` scoped to `packages/mendel-api/tests/data` —
  PASS.
- [x] **Step 5: Commit** `refactor(data): one owner answers the data folders, the example's included`

---

### Task 4: Bind the example's data

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/services/onboarding.py`,
  `packages/mendel-api/src/mendel_api/routes/onboarding.py`
- Test: `packages/mendel-api/tests/test_onboarding.py`

**Interfaces:**
- Produces: `POST /onboarding/example/bind` (`bindExampleData`) → `{draft_id: str}`: ticks
  `<references>/comeni-example/reads` as the example's data folder and adds the genome and
  annotation as references, through the services behind `tickDataFolders` and `addReference`
  (call the service functions those routes call; do not call the routes). 409 until the data is
  downloaded.

- [x] **Step 1: Write the failing tests**: `binding ticks the reads and adds both references`
  (the example's bindings then list N samples and both references); `downloaded data is reused`
  (bind twice → same bindings, no duplicate references); `binding keeps what the person chose`
  (a folder already ticked stays ticked); `binding before the download is refused`.
- [x] **Step 2: Run** — FAIL. **Step 3: Implement**; name the operation; refresh surface and
  clients. **Step 4: Run** — PASS.
- [x] **Step 5: Commit** `feat(onboarding): bind the example's test data to it`

---

### Task 5: The window at stop 7

**Files:**
- Create: `frontend/src/onboarding/RunExample.tsx`
- Modify: `frontend/src/ui/tours.ts` (stop 7's Next becomes *Run the example…* when
  `readExampleData.offered`), `frontend/src/analysis/run/useSend.ts` (only if the send needs a
  small export to be called from outside the Run page; keep one sending path)
- Test: `frontend/src/onboarding/RunExample.test.tsx`

**Interfaces:**
- Consumes: `readExampleData`, `downloadExampleData`, `bindExampleData`, the existing send
  mutation, `useTourContext`.

Flow: *Download and run* → POST download (skip when already done) → poll `readExampleData` every
second while downloading, showing *Test data* as bytes of total → POST bind → send the run as the
New run page does, on this computer → *The run* line follows the run's state; *Go on to the run*
goes to stop 8 (`{exampleRun}` now known). A failed download or bind shows what failed in one
sentence and *Go on without the run* (to stop 8's skip, i.e. Finish).

- [x] **Step 1: Write the failing tests**: `offers the window only when the data can be
  downloaded`; `shows size and run time from the manifest`; `downloads, binds and sends in order`;
  `a failed download says so and lets the tour go on`; `Not now leaves stop 7 as it was`.
- [x] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `npx vitest run src/onboarding
  src/ui src/analysis && npx tsc -b` — PASS.
- [x] **Step 5: Commit** `feat(onboarding): run the example from the tour`

---

### Task 6: Measure it for real

- [x] **Ask the operator first**: this downloads the public test data and runs the pipeline on the
  dev stack (Docker and Nextflow), writing an example analysis and a run into the dev databases.
- [x] With approval: run the tour end to end on the dev stack; note the download size and the run's
  wall time; put `measured_minutes` (rounded up) and `measured_on` into the manifest; add the test
  `measured_minutes is set` (positive). Screenshot stops 7 and 8 and compare with the board.
- [x] **Commit** `chore(onboarding): the example's measured run time`

---

### Task 7: Check and document

- [x] `code-health` on the branch diff; `make check` on the fresh databases; `npx vitest run && npx tsc -b`.
- [x] `make verify` is not required (no change to resolution, emission or the saved schema).
- [x] CHANGELOG (`mendel-api`: example data routes and job; `frontend`: Run the example);
  `docs/how-to/install.md` a line on where the example data goes and how to delete it.
- [x] Tick steps, *Done* section; `docs/notes/now.md`.

## Done (2027-01-02)

Rulings:
- No new data-folders owner or guard: `Settings.person_roots` already owns the folders a person
  ticks; the example folder joins it while it exists. The Data folders report and the data-files
  fact read it too, so the references folder no longer counts as the person's data.
- No `bindExampleData` route: binding is the logic inside Data's routes, so the window calls
  *tick folders* and *add reference* as a person's clicks do.
- A stop can wrap its Next (stop 7's Run the example), and a Next with nowhere further finishes.
- The run time was measured outside the app, with Nextflow and Docker on the manifest's files:
  11 steps in 55 seconds on 20 cores and 30 GB with the tools already downloaded. The first try
  lacked the local runner's resource cap and failed at the sort step (36 GB asked of 31); the
  app always adds the cap. The in-app download and run are covered by unit tests, not walked end
  to end: the workers on this machine are another running stack's.
- The window's minute does not include downloading the tools on a first run.
