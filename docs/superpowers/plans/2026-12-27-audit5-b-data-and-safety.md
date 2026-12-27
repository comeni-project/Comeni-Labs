# Audit 5, plan B: data and safety Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Saved pipelines are either read or refused, decision provenance has one owner, upgrades
can be undone, and schema or registry changes stop costing hand edits across dozens of files.

**Architecture:** Parse `pipeline.yml` once at upload and decide there. Move "who answered, with
what" onto the decision base. Add backup/restore beside the migration. Make tests read versions
and generated fixtures instead of literals.

**Tech Stack:** Python 3.12, Pydantic v2, SQLAlchemy/Alembic, Postgres (`pg_dump`), Make.

**Spec:** [the audit 5 report](../../notes/audit-5-maintainability.md), Plan items 5–7 and Unresolved 1–2 (verified 2026-12-27).

## Global Constraints

- Test databases only: `. env.sh` then `eval make check $TRUTH`.
- `pipeline.yml` is the saved pipeline; publication verifies, it does not re-resolve.
- Preserve why a choice was made, who answered it and the supplying layer.
- Dumps hold sample-derived facts: never written inside the repository; the path is the operator's.
- `make verify` after Tasks 1 and 2 (saved-pipeline schema and resolution are touched).

## Decisions needed before starting

- **Task 1:** refuse bundles saved by 0.0.4 or earlier (stricter, honest) or accept older versions
  through the existing upgrade path and refuse only unreadable ones. Recommended: upgrade where
  `comeni_core` has a migration, refuse otherwise.

## Review Focus

- A bundle with no `pipeline.yml` at all: still admitted as today.
- A `pipeline.yml` from an older schema that the upgrader handles: admitted, upgraded copy used.
- A `FactDecision` in replay, proposals, stale_reasons, orphaned and the report: no AttributeError anywhere.
- `make restore` against a database newer than the dump: refused, not half-applied.
- A registry bump followed by `make fixtures`: `make check` green with no hand edits.

---

### Task 1: Refuse an unreadable pipeline at upload

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/services/artifacts.py:81-84, 103-121, 169-240`
- Modify: `packages/comeni-core/src/comeni_core/artifact/pipeline.py:650-669` (`pipeline_of`)
- Test: `packages/wiener-api/tests/test_artifacts.py`

**Interfaces:**
- Produces: `pipeline_of(bundle) -> Pipeline | None` returns `None` only when the file is absent; a present, unreadable file raises `UnreadablePipeline(coded("MD0207", …))`. `admit` turns that into the upload refusal; every other reader receives an already admitted bundle.

- [ ] **Step 1: Write the failing tests:** `test_a_bundle_from_a_newer_schema_is_refused`; `test_a_bundle_with_an_unknown_field_is_refused`; `test_an_admitted_samplesheet_pipeline_never_reads_as_direct` (the version+1 bundle from the audit probe today yields `('direct', [])`).
- [ ] **Step 2: Run them.** Expected: three FAILs (admitted).
- [ ] **Step 3: Implement** per the decision above; delete the `except Exception: return None`.
- [ ] **Step 4: Run** `eval make check $TRUTH`; commit `fix(wiener): a pipeline that cannot be read is refused at upload`.

### Task 2: One owner for a decision's answer

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/plan/decision.py:97-193`
- Modify readers: `mendel_resolver/replay.py:105-182`, `proposals.py:86-124`, `resolve.py:180,214,388,515-524`, `mendel_compiler/pipeline_file.py:215`, `comeni_core/artifact/pipeline.py:953,963`, `comeni_report/facts.py:217-221`
- Test: `packages/comeni-core/tests/test_decision.py`, `packages/mendel-resolver/tests/test_replay.py`

**Interfaces:**
- Produces on the decision base: `answer` (the value used), `source: Source` (HUMAN, MODEL or RESOLVER), `by_person: bool`. `FactDecision` → `None`, `RESOLVER`, `False`.

- [ ] **Step 1: Write the failing tests:** `test_a_pipeline_with_a_fact_decision_goes_through_stale_reasons_and_orphaned` (AttributeError today); `test_one_record_reads_the_same_source_in_replay_proposals_and_the_report` (a record with `model_override != chosen`).
- [ ] **Step 2: Run them.** Expected: FAIL (AttributeError; HUMAN/RESOLVER vs MODEL).
- [ ] **Step 3: Implement (Extract Method):** the three properties; replace every direct read of `human_override`/`model_override`/`chosen` outside `decision.py` (grep proves none left); the source rule is written once.
- [ ] **Step 4: Run** `eval make check $TRUTH` then `make verify`; check `test_digest` unchanged (no serialisation change). Commit `fix(core): a decision says who answered it, once`.

### Task 3: Back up before migrating

**Files:**
- Create: `tools/backup.py` (extracted from `tools/consolidate_postgres.py`'s fingerprint and archive helpers; single server)
- Modify: `tools/consolidate_postgres.py` (imports the extracted helpers), `Makefile` (`backup`, `restore`; `dev`/`prod` call `backup` first when a database exists), `docs/how-to/install.md` (Upgrade section), `docker-compose.yml:164,390` and `ops/compose/prod.yml:34` only if the migrate command needs a marker
- Test: `tests/tools/test_backup.py`

- [ ] **Step 1: Write the failing test** `test_backup_then_restore_gives_the_same_fingerprint` against the `mendel_truth` / `wiener_truth` databases (insert rows, back up, truncate, restore, compare fingerprints). Expected: FAIL (no module).
- [ ] **Step 2: Implement** `backup(url, out_dir) -> Path` and `restore(url, archive)`; restore refuses when the archive's Alembic head is behind the database's.
- [ ] **Step 3: Add** `test_restore_refuses_an_archive_older_than_the_database`.
- [ ] **Step 4: Write** the Upgrade section: back up, pull, start, how to restore; one home, linked from release notes.
- [ ] **Step 5: Run** `eval make check $TRUTH` and `make doc-sizes`; commit `feat(ops): back up before migrating, and restore`.

### Task 4: Schema-version-free tests

**Files:**
- Rename: `tests/fixtures/pipeline-v11/` → `tests/fixtures/saved-pipeline/`
- Modify: the 30 files holding `version: 11` / `pipeline-v11` (list with `grep -rlE "version: 11\b|\"version\": 11\b|pipeline-v11" packages frontend/src tests`)
- Create: a recorded `frontend/src/testing/schema-version.json`, held equal to `SCHEMA_VERSION` by a Python test like the other recorded fixtures

- [ ] **Step 1: Write the failing test** `test_no_test_writes_the_schema_version_by_hand` (grep the test trees for the literal; expected FAIL listing ~30 files).
- [ ] **Step 2: Implement:** Python tests import `SCHEMA_VERSION`; TypeScript tests import the recorded value; the fixture folder loses its number. Tests about a specific old version (upgrade tests) keep their literal and are allow-listed by name.
- [ ] **Step 3: Run** `eval make check $TRUTH` and vitest; commit `test: the schema version has one owner in the tests`.

### Task 5: `make fixtures`

**Files:**
- Create: `tools/regenerate_fixtures.py`; Modify: `Makefile`, `docs/how-to/development/release.md` (registry bump step)
- Regenerates: `packages/comeni-core/tests/test_digest.py`'s pinned digests (move them to a data file first), `packages/comeni-report/tests/golden/example.*`, `tests/fixtures/saved-pipeline/pipeline.yml`, `packages/wiener-api/tests/wiener_files.py` data. `tests/emit/test_counts.py` stays hand-written on purpose (it states the registry's rules).

- [ ] **Step 1: Write the failing test** `test_fixtures_are_what_make_fixtures_writes`: runs the generator into a temp dir and compares with the committed files. Expected: FAIL (no generator).
- [ ] **Step 2: Implement** the generator from `mendel build examples/rnaseq.yml` output; it writes, never edits by pattern.
- [ ] **Step 3: Check against history:** check out the parent of `e556bbd2` in a scratch worktree, bump the registry to v0.9.2, run `make fixtures`; the diff matches `e556bbd2`'s fixture changes (except `test_counts.py`).
- [ ] **Step 4: Run** `eval make check $TRUTH`; commit `feat(dev): make fixtures regenerates what a registry release moves`.

### Task 6: Close

- [ ] `make verify`; CHANGELOG; `code-health` on the branch; one fresh whole-branch review.
