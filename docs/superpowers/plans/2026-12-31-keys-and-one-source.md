# Keys and one source Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** every link between records has a key the database enforces where it can, everything uses
it, and each fact has one source (0.1.6).

**Architecture:** migrations in `packages/wiener-api/migrations` and `packages/mendel-api/migrations`;
code moves to the keys; copies are deleted.

**Tech Stack:** SQLAlchemy, Alembic, Postgres, React.

**Spec:** `docs/superpowers/specs/2026-12-31-keys-and-one-source-design.md`

## Global Constraints

- No compatibility for runs from before #536: existing uploads with no analysis become `hand`.
- A name is fixed once made; the label is the rename. A removed place is soft-deleted.
- Every foreign-key refusal reaches a person as a sentence (`IllegalValue`, `Refusal`), never a 500.
- `make lint` over the whole repo and the architecture map regenerated before every push.
- Replaced code is deleted in the same task that replaces it.

## Review Focus

- A whole-list save of places that renames one: refused, nothing changed.
- Removing a place while a run is being submitted to it: one of the two wins, never both.
- A registry test run is found by its test after its display name changes.
- Home with more runs than one page used to hold still shows each analysis's latest.
- A draft migrated with no build reads as not kept, never as up to date.

---

### Task 1: what sent a run (Wiener)
- [x] Tests: upload with `analysis` → `sent_by=analysis`; with `test` → `registry`; neither → `hand`;
      `analysis=""` refused (`{1,64}`); `CHECK`s hold on Postgres; `GET /api/runs?analysis=a` lists
      only `a`'s runs, all of them; `GET /api/runs/latest?analyses=a,b` gives each one's newest.
- [x] Migration: `run_artifact.sent_by` (default `hand`), `analysis` nullable (`""` → null, `hand`),
      `test` column, the two `CHECK`s. Model, upload route, list filter, latest route, client regenerated.

### Task 2: senders and the browser use the key
- [x] Forge (`wiener_runner.submit`) sends `sent_by=forge`; registry tests send `test=fingerprint` and
      join runs by `test`; the run page asks `?analysis=`; Home asks the latest route. `belongsTo`,
      `numbered`'s filter, `latestFor` and `ownerOf` lose the digest; tests updated; docstrings of
      `kept_runs`, `DraftRow.run_identity`, `artifacts.run_identity` say what the digest is for now.

### Task 3: places as a table (Wiener)
- [x] Tests: whole-list save diffed into rows; rename refused; removal soft-deletes, refused while a
      run waits or goes (under the run's lock); a removed place is not offered and keeps its runs'
      label; `runner_check` cascades; FK refusal is `IllegalValue`; migration from JSON (bad records,
      duplicates, `local`, runs on places already gone) on Postgres.
- [x] Migration: `runner` table, data moved, `run`→`runner` and `runner_check`→`runner` FKs, the
      `running.runners` row deleted. A `Store` for that key in `services/installation.py`; `configured`
      reads rows; this computer's `at_once` in its row; `AT_ONCE_HERE` deleted (catalogue, golden,
      tests); `places_in_use` and the `places.ts` gone-place branch deleted; the form makes `name`
      read-only once saved.

### Task 4: Mendel clean-ups
- [x] Tests: each invocation FK refuses a dangling id; a draft with no build reads as not kept after
      the migration; the proposal's pull request is read from `forge_pull_request`; dependencies are a
      table with FKs; `kept_runs` has one computation.
- [x] Migration: drop `*_revision.turn_id`, `*_revision.proposal_id`, `forge_proposal.pull_request`,
      `pipeline_draft.kept_graph`; invocation FKs `NOT VALID` → clean → validate;
      `forge_proposal_dependency`; build-less drafts `kept_at = NULL`. Code: `_changed` drawing branch
      and keep's drawing validation deleted; store reads the pull request and dependencies.

### Task 5: links held in settings JSON
- [x] Tests: a model connection's name cannot change once saved; one in use by a task cannot be
      removed (refused, tasks named); a cloud folder names its source by name and survives a bucket
      edit.
- [x] Code in `comeni-core` settings (refusal hook, already there) and `mendel_api/services/data`.

### Task 6: release 0.1.6
- [x] Changelog, versions (`pyproject`s, `package.json`, `uv lock`, `make client`), guard-ledger rows,
      `make check`, migrations tried on a copy of the dev databases, browser check, PR.

## Deviations

- Task 3: `runner_check` keeps no foreign key to `runner`. Trying the migration on a copy of the
  branch database showed it holds the checks of cloud data sources too, keyed `source:<name>`: one
  free-text column mixing two kinds. Raised with the operator as its own finding.
- Task 3: a place's kind, label and runs at once stay in its `record`, not columns beside it, so
  each fact has one copy; the row's columns are its key and its removal.
- Task 3: `running.at_once_here` stays a setting on the page, stored in this computer's row by the
  store, instead of being deleted: one home for the value, no change to Settings.
- Task 3: the race test caught `put_places` counting a place's runs before locking it; fixed.
- Task 3: the `refusals` hook added to `Installation` in 0.1.5 had no user once the store refused;
  deleted with its test.
- Task 4: `pipeline_observation.invocation_id` and `forge_proposal_revision.invocation` are never
  written either (the agent's `Command` and the decision services leave them empty); they got
  their foreign keys as decided, and are flagged to the operator as unwired provenance.
- Task 4: the preview's drawing validation for a build-less draft was legacy too; it now says
  there is no pipeline yet (MI0219).
- Task 4: a dependency on a missing proposal needed its own refusal (MF0544): the store read every
  integrity error as a race (MF0506), which would have told a person the wrong thing.
- Task 4: the test fixtures' truncation lists were completed from the database's own foreign keys,
  instead of lists kept by hand, which the new keys had broken.
- Task 4: Mendel's migration moves dependencies in one SQL statement: the migration tests render
  every migration as static SQL.
- Task 5: a cloud folder keeps finding its source by URI. The URI is where the files are; the
  source is which credentials can read it, by the longest matching root. Storing the source's name
  on the folder would follow a source edited to another bucket and read the wrong place: a second
  source for the location, not a key. Raised with the operator.
- Task 5: a saved connection's name was already read-only in its form; only the server side was
  missing. The connection `.env` gives is never refused: it goes when `.env` stops giving it.
