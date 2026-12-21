# One Source of Truth Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every thing on the pipeline and data paths is one immutable object with one identity, and
every screen, file, run and destination reads it.

**Architecture:** The objects live in `comeni-core`. The engine makes a `Build`, the scan makes a
`Dataset`, and everything else is a view of one of them. Faults are fixed by moving their code onto
the objects, not where they show.

**Tech Stack:** Pydantic, FastAPI, SQLAlchemy/Alembic, Nextflow, React.

**Spec:** [identity](../specs/2026-12-20-one-identity-design.md), which governs;
[pipeline](../specs/2026-12-19-one-pipeline-design.md); [data](../specs/2026-12-20-one-dataset-design.md).

## Global Constraints

- The faulty behaviour is written as a failing test before its code changes. Guards go in
  `tests/fixtures/guard-ledger.md`.
- A view is made by a function of its object and is never an input. No path, sample name or file
  content enters a pipeline, a log or a table other than the analysis's data.
- Objects and digests are pure: no network, no clock. Reading stamps is an adapter's work.
- `pipeline.yml` stays at version 11.
- Finding numbers (P, D, I) are those in `docs/notes/audits.md`. Tick them there when fixed.

## Review Focus

1. A registry update between building and saving: saving refuses or builds again, never mixes.
2. Two browser tabs on one analysis: the second save does not overwrite a newer build.
3. A sample re-paired after labels were typed: the labels follow.
4. A dataset of thousands of files: checking stamps before launch stays quick.
5. A run started on 0.0.4 and opened on 0.0.5: it is shown, and says what it does not know.

---

**Everything here is 0.0.5** (operator, 2026-12-20). It is not published until the audit in Task 14 is
clean and the operator says so.

## Part 1: right results

### Task 1: Identities
- Create `comeni_core/identity.py`: `Identity` (a digest that says what it is of), `Kind`, and
  `Identified`, the frozen superclass every main object extends. A subclass names its `kind`, and in
  `not_identity` any field that does not count, with the reason.
- Create `tests/support/awkward.py` (the shared data) and `tests/support/contracts.py`:
  `every_field_counts(obj, identity, exempt)`, `survives_storage(obj)`.
- [x] Tests: two kinds never compare equal; the contracts catch a planted uncounted field.
- [x] Implement, guards, commit.

### Task 2: `Build`, and saving it (P1–P6)
- Create `comeni_core/artifact/build.py`: `Build(pipeline, placed, sites, made_from)`, `.record_digest`.
- Create `mendel_api/services/builds.py`: `BuildStore.current / keep / kept`; a migration stores builds.
- `drafts.keep`, `preview`, `emitted`, `up_to_date` and the drafts list read the store.
- [x] Tests, failing today: the audit's 13 goals, saved file equal to the build field by field; a
  person's value reaches the file, the config and a reopened file; a per-sample tool runs only on its
  samples; a changed value reads as changed since saved; a registry that moved is refused.
- [x] Implement; delete `_materialised`, `committed`, `_restamped`, `DraftProvenance`; commit.

### Task 3: Every choice lands (P1)
- `Build` checks each value, tool, exclusion and source in `Decisions` against its pipeline.
- [x] Tests: a choice that cannot apply is reported with its reason to the person and the agent.
- [x] Implement with a new diagnostic, commit.

### Task 4: `Bundle` and the run digest (I2, I3, I4)
- Create `mendel_compiler/bundle.py`: `Bundle.of(build, modules)`, `.files`, `.run_digest`, `.verify()`.
- Opening a file compares run digests. Its explanation walks every field, so it cannot be silent.
  Wiener verifies on arrival and before launch, and stores the run digest.
- [x] Tests: the run digest changes exactly when the bytes do, over the 158 changes; a review changes
  nothing; altered tool code is refused in both places.
- [x] Implement; delete `differences` as a test of equality; commit.

### Task 5: `DataFile`, `Sample`, `Dataset` (D2, D3, D5, D10, I1, I6)
- Create `comeni_core/data/`: the three classes, `SampleKey`, `stamp`. The scan makes a `Dataset`;
  labels, fixes and left-out marks hold sample identities. A migration moves today's labels.
- The samplesheet carries keys; `main.nf` refuses an unsafe one.
- [x] Tests with the awkward data: labels follow when folders change; a link keeps its own name; a
  failed scan keeps the last dataset; no name reaches a script; a changed file is named and stops the
  run; stated and measured values compared for each sample (D4).
- [x] Implement, commit.

### Task 6: `Placement` (D1, D9, D11, D12)
- Create `wiener_core/placement.py`: the plan. Each runner becomes a `Destination` that delivers one
  planned file and confirms it. The download uses the same plan.
- [x] Tests: one contract for local, SSH, AWS, Azure and the zip, with the awkward data; every cell
  holds its own sample's bytes; two files in one place cannot be planned; uploads hold no lock.
- [x] Implement, commit.

### Task 7: A run ends truthfully (D6, D7, D8)
- The manifest is written at launch. A failure before launch ends the run with its reason. Results
  are compared with what the run published.
- [x] Tests: a failed upload, a lost results copy and a half copy each read as what they are.
- [x] Implement, commit.

### Task 8: The relay, and the yeast run
- [x] One test takes an analysis from folders to results for every destination and compares the
  identities at each handover.
- [x] Run the yeast analysis: each sample through one aligner, RAP1_IAA_REP2 through HISAT2, a
  hand-set value in the output. Check that per-sample routing does not stop on trimmed reads.
- [x] `make check`, guards, slow tests. The notes for 0.0.5 say which earlier runs to repeat.

## Part 2: one view of everything

### Task 9: `Drawing` (P8)
- [x] One `drawing_of(pipeline)` for Build, Run, report and layout, joins included. Guard.

### Task 10: The Run page reads its run (P7, I5, D7)
- [x] Wiener serves the run's own drawing, samples and data. Outputs find samples by key. Test: change
  the analysis after a run; the run's page does not change.

### Task 11: `Question` (P3)
- [x] One list for the agent, canvas, run sheet, drafts list and report. The agent raises
  strandedness. Delete the five definitions.

### Task 12: `Fact` (I7)
- [x] One class; stores and views use it. Guard on makers.

### Task 13: Remove what is left
- [x] Delete drawn-graph saving, the draw and compare routes, and the drawing's engine route. Move
  test fixtures to a test-only builder.

### Task 14: Audit again
- [ ] Run audits 1 to 3 again with the same probes, on every destination. Anything found is fixed, and
  gets the contract that should have caught it. Then the version bump, ready to publish.

Then #672, which needs a record that can be trusted, and the first case study.

## Deviations

- **Task 2.** A draft drawn through the API, with no conversation, is still resolved from its drawing,
  in one place (`builds.from_drawing`). It needs `DraftProvenance` and `_restamped`, so those go with
  drawn drafts in Task 13. Nothing the app makes takes that path.
- **Task 2.** When the tools changed since a build, saving builds again rather than refusing.
- **Task 2.** The engine now records a value the AI set as a decision. Only the old save path did, so
  the count of the AI's choices would have been lost with it.
- **Task 4.** `Bundle` is in `comeni_core/artifact/bundle.py`, because Wiener works out the same
  identity and does not depend on the compiler. Saving writes the workflow and config too, and what
  was saved is what is sent; it used to be emitted again on the way.
- **Task 4.** `differences` stays, as the words for a difference. Whether there is one is asked of
  the emitted bytes.
- **Task 5.** A sample's identity is where its files are and what they were found as, without their
  stamps: a sequencing run repeated into the same file is the same sample, and another dataset.
- **Task 5.** A label whose sample is only absent is kept, so it returns when its folder is ticked
  again.
- **Task 5.** The one `Fact` of a sample is `comeni_core.data.fact.Fact`, made here because `Sample`
  holds it. Task 12 has the other fact classes.
- **Task 6.** `Placement` is in `comeni_core/data/`, because the download in Mendel uses it too.
- **Task 7, found on the way.** A run whose Nextflow died before it spoke read *launching* for good,
  and a run on a cluster never recorded what it measured, because that was read before the results
  came home. Both are fixed. A run can be cancelled while its files are being sent.
- **Task 7.** A run sent by hand, without a dataset, still runs; its manifest lists its files alone.
- **Task 8, found on the way.** `test_the_refusal_actually_fires_and_names_the_id` imported a name that
  had moved, and was skipped wherever Nextflow is not installed, so nobody saw it.
- **Task 10.** Wiener serves the file a run used and Mendel draws it (`POST /pipeline/drawing`), so there
  is one drawing code and neither service learns the other. A run is drawn where the layout puts its
  steps, not where a person dragged them on Build since.
- **Task 10.** Found on the way: a run refused with one plain sentence showed *refused, with no reason
  given*.

- **Task 11.** `OpenQuestion` is its own class rather than a `review.Question`: that one is a question
  put to a reviewer with candidates, and served beside it, two classes named `Candidate` clashed in the
  API. The report now counts what the app counts: an optional setting no longer reads as undecided.
- **Task 12.** The audit counted ten classes for a fact; most are other things: a decision about the
  analysis's fact, the wire to the measuring process, a run's event, a page's line. The one duplicate,
  what a measurer found in one sample, is now `Fact` alone. `test_one_fact.py` lists the other things
  with why, and fails on a new class holding a measurement and a value.
- **Task 13.** The draw and compare routes went first. Then, on the operator's word (2026-12-21,
  "keep only 1"), the rest of the drawing path: a draft is created with a name and renamed, never made
  or changed from a drawing; its build is only ever the engine's; the stamps a drawing carried and
  their column are gone. The page's **Keep** no longer sends a drawing either: for a page that owned no
  draft it made one from its drawing, and for one that did it saved the drawing over the build when the
  two differed. The code that turned a drawing into a pipeline is a test fixture now
  (`tests/support/drawn.py`), used by compiler and resolver tests that draw small pipelines by hand;
  `test_one_builder.py` stops any package using it.
- **Task 14.** The audits again: every field of all 13 kinds of pipeline changed alone (1,614 changes
  that run differently, every one named when a file is opened); the relay at every destination and
  the download; the yeast analysis through both apps and real Nextflow; the pages in a browser at
  desktop and phone width. Found and fixed: a finished run read *0 of 5 samples finished* when its
  samples went through different aligners. Version set to 0.0.5, not tagged.
