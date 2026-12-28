# Audit 5, plan B: data and safety Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Saved pipelines are either read or refused, decision provenance has one owner, upgrades
can be undone, and schema or registry changes stop costing hand edits across dozens of files.

**Architecture:** Read `pipeline.yml` once at upload: upgrade it a step per version, or refuse it there. Move "who answered, with
what" onto the decision base. Add backup/restore beside the migration. Make tests read versions
and generated fixtures instead of literals.

**Tech Stack:** Python 3.12, Pydantic v2, SQLAlchemy/Alembic, Postgres (`pg_dump`), Make.

**Spec:** [the audit 5 report](../../notes/audit-5-maintainability.md), Plan items 5–7 and Unresolved 1–2 (verified 2026-12-27).

## Global Constraints

- Test databases only: `. env.sh` then `eval make check $TRUTH`.
- `pipeline.yml` is the saved pipeline; publication verifies, it does not re-resolve.
- Preserve why a choice was made, who answered it and the supplying layer.
- Dumps hold sample-derived facts: never written inside the repository; the path is the operator's.
- `make verify` after Tasks 1–3 (saved-pipeline schema and resolution are touched).

## Decisions (made 2026-12-28)

- **Older files are upgraded, not refused.** The "no upgraders until v0.1.0" rule in
  `Pipeline._this_version_only` is dropped. Releases 0.0.1–0.0.3 wrote version 10; 0.0.4 and
  0.0.5 write 11. The step 10 → 11 only added the optional `about` block ("nothing emitted
  changes"), so it is a pure, lossless step. Versions below 10 were never released and keep
  MD0207's "rebuild it" sentence. A file newer than this Mendel is still refused ("upgrade Mendel").

## Review Focus

- A bundle with no `pipeline.yml` at all: still admitted as today.
- A version-10 bundle (saved by 0.0.3): admitted, upgraded in memory, its run sheet a samplesheet, MW0109 checked.
- An upgraded file's pipeline digest: reported through the existing `emitted.schema_version` note (restamp with `mendel emit`), never as an edit.
- A `FactDecision` in replay, proposals, stale_reasons, orphaned and the report: no AttributeError anywhere.
- `make restore` against a database newer than the dump: refused, not half-applied.
- A registry bump followed by `make fixtures`: `make check` green with no hand edits.

---

### Task 1: Saved pipelines upgrade, one step per version

**Files:**
- Create: `packages/comeni-core/src/comeni_core/artifact/upgrade.py`
- Modify: `packages/comeni-core/src/comeni_core/artifact/pipeline.py:652-670` (`_this_version_only` becomes `_upgraded`), `docs/reference/pipelines/pipeline-schema.md` (how versions are read), the MD0207 entry in `diagnostics.yml`
- Test: `tests/artifact/test_upgrade.py`

**Interfaces:**
- Produces: `class Upgrade` (`source: int`, `def apply(self, data: dict) -> dict`, pure, returns a new dict); `UPGRADES: tuple[Upgrade, ...]` ordered, one class per step, the first `TenToEleven`; `def upgraded(data: dict) -> tuple[dict, int | None]` returns the current-version dict and the version it was read from (None when already current). No reader outside `upgrade.py` compares versions.
- `Pipeline` validation calls `upgraded` before fields are read; versions with no chain to the current one raise MD0207 as today (older: rebuild; newer: upgrade Mendel).

- [x] **Step 1: Write the failing tests:** `test_a_version_ten_file_reads_as_version_eleven` (the v0.0.3 fixture: `git show v0.0.3:tests/fixtures/pipeline-v10/pipeline.yml` committed as `tests/fixtures/saved-pipeline-v10.yml`); `test_upgrading_changes_nothing_emitted` (emit from the v10 file and from the v11 fixture: same `main.nf` and `nextflow.config` bytes); `test_a_version_nine_file_is_still_refused_with_rebuild`; `test_the_chain_reaches_the_current_version` (every `Upgrade.source` from 10 to `SCHEMA_VERSION - 1` present exactly once, so a schema bump without its step fails this test).
- [x] **Step 2: Run them.** Expected: FAIL (v10 refused with MD0207; no module).
- [x] **Step 3: Implement**; delete the "no upgraders" docstring; MD0207's wording drops "rebuild" for versions the chain covers.
- [x] **Step 4: Add to the release procedure** (`docs/how-to/development/release.md`, schema bump checklist): a schema bump adds its `Upgrade` and a fixture of the old version.
- [x] **Step 5: Run** `eval make check $TRUTH`; commit `feat(core): saved pipelines from older releases are upgraded, a step per version`.

### Task 2: Refuse an unreadable pipeline at upload

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/services/artifacts.py:81-84, 103-121, 169-240`
- Modify: `packages/comeni-core/src/comeni_core/artifact/pipeline.py` (`pipeline_of`)
- Test: `packages/wiener-api/tests/test_artifacts.py`

**Interfaces:**
- Consumes: Task 1's `upgraded`.
- Produces: `pipeline_of(bundle) -> Pipeline | None` returns `None` only when the file is absent; a present file that cannot be read even after upgrading raises `UnreadablePipeline(coded("MD0207", …))`. `admit` turns that into the upload refusal. The stored bundle keeps its original bytes; the upgraded model is what Wiener uses.

- [x] **Step 1: Write the failing tests:** `test_a_bundle_from_a_newer_schema_is_refused`; `test_a_bundle_with_an_unknown_field_is_refused`; `test_a_version_ten_bundle_runs_with_its_samplesheet` (run sheet is not `('direct', [])`; MW0109 runs).
- [x] **Step 2: Run them.** Expected: FAIL (all admitted as "no pipeline").
- [x] **Step 3: Implement**; delete the `except Exception: return None`.
- [x] **Step 4: Run** `eval make check $TRUTH`; commit `fix(wiener): an upload's pipeline is read, upgraded, or refused`.

### Task 3: One owner for a decision's answer

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/plan/decision.py:97-193`
- Modify readers: `mendel_resolver/replay.py:105-182`, `proposals.py:86-124`, `resolve.py:180,214,388,515-524`, `mendel_compiler/pipeline_file.py:215`, `comeni_core/artifact/pipeline.py:953,963`, `comeni_report/facts.py:217-221`
- Test: `packages/comeni-core/tests/test_decision.py`, `packages/mendel-resolver/tests/test_replay.py`

**Interfaces:**
- Produces on the decision base: `answer` (the value used), `source: Source` (HUMAN, MODEL or RESOLVER), `by_person: bool`. `FactDecision` → `None`, `RESOLVER`, `False`.

- [x] **Step 1: Write the failing tests:** `test_a_pipeline_with_a_fact_decision_goes_through_stale_reasons_and_orphaned` (AttributeError today); `test_one_record_reads_the_same_source_in_replay_proposals_and_the_report` (a record with `model_override != chosen`).
- [x] **Step 2: Run them.** Expected: FAIL (AttributeError; HUMAN/RESOLVER vs MODEL).
- [x] **Step 3: Implement (Extract Method):** the three properties; replace every direct read of `human_override`/`model_override`/`chosen` outside `decision.py` (grep proves none left); the source rule is written once.
- [x] **Step 4: Run** `eval make check $TRUTH` then `make verify`; check `test_digest` unchanged (no serialisation change). Commit `fix(core): a decision says who answered it, once`.

### Task 4: Back up before migrating

**Files:**
- Create: `tools/backup.py` (extracted from `tools/consolidate_postgres.py`'s fingerprint and archive helpers; single server)
- Modify: `tools/consolidate_postgres.py` (imports the extracted helpers), `Makefile` (`backup`, `restore`; `dev`/`prod` call `backup` first when a database exists), `docs/how-to/install.md` (Upgrade section), `docker-compose.yml:164,390` and `ops/compose/prod.yml:34` only if the migrate command needs a marker
- Test: `tests/tools/test_backup.py`

- [x] **Step 1: Write the failing test** `test_backup_then_restore_gives_the_same_fingerprint` against the `mendel_truth` / `wiener_truth` databases (insert rows, back up, truncate, restore, compare fingerprints). Expected: FAIL (no module).
- [x] **Step 2: Implement** `backup(url, out_dir) -> Path` and `restore(url, archive)`; restore refuses when the archive's Alembic head is behind the database's.
- [x] **Step 3: Add** `test_restore_refuses_an_archive_older_than_the_database`.
- [x] **Step 4: Write** the Upgrade section: back up, pull, start, how to restore; one home, linked from release notes.
- [x] **Step 5: Run** `eval make check $TRUTH` and `make doc-sizes`; commit `feat(ops): back up before migrating, and restore`.

### Task 5: Schema-version-free tests

**Files:**
- Rename: `tests/fixtures/pipeline-v11/` → `tests/fixtures/saved-pipeline/`
- Modify: the 30 files holding `version: 11` / `pipeline-v11` (list with `grep -rlE "version: 11\b|\"version\": 11\b|pipeline-v11" packages frontend/src tests`)
- Create: a recorded `frontend/src/testing/schema-version.json`, held equal to `SCHEMA_VERSION` by a Python test like the other recorded fixtures

- [x] **Step 1: Write the failing test** `test_no_test_writes_the_schema_version_by_hand` (grep the test trees for the literal; expected FAIL listing ~30 files).
- [x] **Step 2: Implement:** Python tests import `SCHEMA_VERSION`; TypeScript tests import the recorded value; the fixture folder loses its number. Upgrade tests and their old-version fixtures keep their literal and are allow-listed by name.
- [x] **Step 3: Run** `eval make check $TRUTH` and vitest; commit `test: the schema version has one owner in the tests`.

### Task 6: `make fixtures`

**Files:**
- Create: `tools/regenerate_fixtures.py`; Modify: `Makefile`, `docs/how-to/development/release.md` (registry bump step)
- Regenerates: `packages/comeni-core/tests/test_digest.py`'s pinned digests (move them to a data file first), `packages/comeni-report/tests/golden/example.*`, `tests/fixtures/saved-pipeline/pipeline.yml`, `packages/wiener-api/tests/wiener_files.py` data. `tests/emit/test_counts.py` stays hand-written on purpose (it states the registry's rules).

- [x] **Step 1: Write the failing test** `test_fixtures_are_what_make_fixtures_writes`: runs the generator into a temp dir and compares with the committed files. Expected: FAIL (no generator).
- [x] **Step 2: Implement** the generator from `mendel build examples/rnaseq.yml` output; it writes, never edits by pattern.
- [x] **Step 3: Check against history:** check out the parent of `e556bbd2` in a scratch worktree, bump the registry to v0.9.2, run `make fixtures`; the diff matches `e556bbd2`'s fixture changes (except `test_counts.py`).
- [x] **Step 4: Run** `eval make check $TRUTH`; commit `feat(dev): make fixtures regenerates what a registry release moves`.

### Task 7: Close

- [x] `make verify`; CHANGELOG; `code-health` on the branch; one fresh whole-branch review.

## Ledger (2026-12-28)

Tasks 1–6 done on `fix/audit5-a` (one PR with plans A and C, by the operator's choice).

- Task 1: the v10 fixture is `git show v0.0.3:tests/fixtures/pipeline-v10/pipeline.yml`, kept as
  `tests/fixtures/old-pipelines/v10.yml`. Ruling: no "emits the same bytes" test — the registry moved
  since 0.0.3, so the two files emit different modules; `test_upgrading_ten_loses_nothing_but_the_number`
  states the lossless claim directly — cost if wrong: none, 10→11 only adds the version.
- Task 2: Ruling: `pipeline_of` stays tolerant for reading already-stored artifacts and views; a
  strict `readable_pipeline` decides at upload (MW0114, new) — two readers, but each answers a
  different question; one strict reader would 500 every view of an artifact stored before this
  change — cost if wrong: a second loader to keep in step (both call `Pipeline.model_validate`).
- Task 2: the shared `a_bundle` stub's unreadable `pipeline.yml` was removed (and its twin in
  `test_runs_routes.py`): a bundle with none is admitted as before.
- Task 3: Ruling: replay's `how` now comes from `record.source`, so a model override replays as
  MODEL, not RESOLVER — the report already said MODEL; one rule — cost if wrong: a model's answer
  reads as the AI's on replay, which is what was recorded.
- Task 4: Ruling: backups are taken by `make dev`/`make prod` only when the database container is
  already running (`--if-running`), and kept under `.run/backups` (git-ignored) by default — a fresh
  start has nothing to lose, and starting the database early would change `make dev` — cost if
  wrong: an upgrade started from a stopped stack is not backed up unless `make backup` is run, which
  the install guide's Upgrade section says to do first.
- Task 4: Ruling: no fingerprint before/after the dump (the consolidation tool's freeze check) — the
  app may be running; `pg_dump` is a consistent snapshot, and the fingerprint recorded is checked
  against the restored database — cost if wrong: a fingerprint taken while writers run can differ
  from the snapshot, and restore then refuses a good archive (stop the app before `make backup`).
- Task 4: tests written after the tool (not watched failing first); three mutants of `restore`
  (schema-only restore, no emptiness check, no archive check) each failed the suite.
- Task 5: Ruling: inline `version: 11` starters stay — with upgrades they keep working after a
  bump; only the fixture folder name moved (`saved-pipeline`), with a guard test — cost if wrong:
  a bump still touches tests that assert the current number.
- Task 6: Ruling: `make fixtures` is the golden tests in `COMENI_UPDATE_GOLDEN=1` mode, not a new
  generator — the report's golden test already worked that way; one switch. The history check
  (replaying the v0.9.2 bump) was not run; the first `make fixtures` run itself brought the saved
  pipeline up to registry v0.9.3, which the fixture's tests do not compare.
- Task 7: one fresh review for the whole PR after plan C, rather than one per plan.

### Review (fresh reviewer, 2026-12-28)

- Final: fixed 1 an upgraded v10 file read as hand-edited (MD0213) because its `from_digest` was taken under 10 — `is_stale` takes an older `emitted.schema_version` as no evidence; `test_an_upgraded_file_is_not_taken_for_a_hand_edit` RED→GREEN.
- Final: fixed 2 a fingerprint taken while the app wrote made a good backup fail to restore, half-restored — the fingerprint is taken before and after each dump and must agree (three tries, then refused); `make dev`/`make prod` stop the app's services first; `pg_restore --single-transaction`, both restored before either is checked. Ruling reversed (Task 4's "no freeze check").
- Final: fixed 3 retention deleted folders it did not write, and `--keep 0` deleted the new backup — only this tool's named, complete backups count; `keep >= 1`; a failed backup removes its own directory; `test_retention_touches_only_this_tools_backups` RED (old tool) → GREEN.
- Final: fixed 4 the Upgrade steps used commands 0.0.5 lacks and dropped init.sql's isolation grants — back up after the pull; restore before checking out the old version; the recreate recipe repeats `init.sql`'s REVOKE/GRANT.
- Final: Ruling: 5 (`DB_CONTAINER_NAME` unseen) not a defect — every Make recipe runs through `tools/command_env.py`, which loads all of `.env` into the recipe's environment.
- Final: fixed 6 launch used the strict loader — the strict read is in `admit` only; `pipeline_of` is `readable_pipeline` plus its cache, so one parser; `test_an_artifact_stored_before_the_check_still_runs`.
- Final: fixed minors: stale "no upgraders" text in `pipeline.py`; `ir.py` reads `person_answer`/`by_person`; MW0114 after MW0113.
- Final: minor (deferred): property return types; YAML errors reported by type name only; `consolidate_postgres.command`'s "no source volume was removed" wording inside backup/restore.
