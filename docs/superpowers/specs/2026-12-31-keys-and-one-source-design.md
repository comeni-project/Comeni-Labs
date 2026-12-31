# Keys where they belong, and one source for each link

Status: **approved by the operator on 2026-12-31**, after a review by a fresh agent against the code and
the migrated schemas. Lands as **0.1.6**.

## Why

Seeding examples on the 0.1.5 branch showed analyses built from the same pipeline all listing one
analysis's runs: Home joined runs by a pipeline digest, the run page by the analysis that sent them
(#536), and the `/runs/:id` redirect by a third copy whose fallback never ran. The queue audit the same
day found runs naming a place that no longer existed. The review found a fourth case live: deletion
kept its own list of decision tables and could not delete an analysis holding a newer kind (fixed in
0.1.5). Each comes from a link the databases do not hold, held in code, in more than one way.

The operator's rule: every link has a key the database enforces where it can, everything uses that
key, each fact has one source, a name is a label and an id is a key.

## Sound and left alone

Mendel's decision subjects and revisions (composite keys `(id, subject_id, draft_id)`, foreign keys
both ways, one subject per `(draft_id, subject_key)`); Wiener's `run`, `run_event`, `run_task`,
`run_intent`; the one-live-at-a-time indexes (gate per draft, release cutting, open pull request) and
the unique session per draft.

## Decisions

### 1. What sent a run: one key per kind, required

- `run_artifact.sent_by` ∈ {`analysis`, `forge`, `registry`, `hand`}, default `hand` (a `curl` upload
  keeps working). `analysis` (the draft id) is required when `sent_by = analysis` and null otherwise;
  `test` (the registered test's fingerprint) is required when `sent_by = registry`. `CHECK`
  constraints hold both. No Forge column: Mendel's `forge_test_run.run_id` owns that link.
- Existing uploads with an empty analysis become `hand` in the migration: there are no real old
  runs (operator, 2026-12-31). The digest fallback is deleted from `belongsTo`; the analysis id is the
  only join.
- `ANALYSIS_ID` loses the empty string (`{1,64}`); an empty analysis is null.
- A deleted analysis leaves its runs naming an id that no longer exists: the databases are separate,
  so this is said, not enforced. Those runs are listed under no analysis.
- Registry tests join their runs by `test`, not by the run's display name.
- **Joined on the server**: `GET /api/runs?analysis=<id>` returns that analysis's runs, all of them;
  the run page and Home stop joining a capped page in the browser. Home asks Wiener for each listed
  analysis's latest run in one call (`?analyses=a,b,c&latest=1` or a summary route).
- Docstrings that call the digest the join key are rewritten: `kept_runs` and `DraftRow.run_identity`
  say what the digest is now for (whether the kept file is the one a run ran).

### 2. Places to run: a table, keyed by an id, named by a label

- `runner(lab_id, name, kind, label, config jsonb, secrets jsonb, at_once, removed_at)`, primary key
  `(lab_id, name)`. `name` is fixed once made; `label` is the rename. `removed_at` is a soft delete:
  a removed place keeps its row so its runs keep their place, is never offered, and can be
  restored. This computer is a row (`local`), and its runs-at-once lives in it: the
  `running.at_once_here` setting is deleted.
- `run (lab_id, runner)` → `runner` `ON DELETE RESTRICT`; `runner_check (lab_id, name)` → `runner`
  `ON DELETE CASCADE`.
- Removing a place sets `removed_at`; it is refused while the place has runs waiting or going, now
  under the same row lock a submit takes, so the race closes. A rename is refused (the form makes
  the name read-only once saved).
- Settings keep their shape: the `running.runners` collection reads and writes the table through a
  store for that key, diffing the saved list into adds, changes and removals. A foreign-key refusal
  becomes `IllegalValue`, never a 500. Sealed secrets move verbatim; no key is needed to migrate.
- Migration: one row per JSON record (records that fail validation, duplicates, or a record named
  `local` are left out and logged, as the code does today), a `local` row, and a removed row for any
  `run.runner` with no record (kind from `run.executor`). Then the foreign keys.
- Deleted with it: `places_in_use`, the `places.ts` branch for a place no longer set up, the
  `running.runners` settings row.

### 3. Mendel references

- `*_revision.turn_id` and `*_revision.proposal_id` are never written: dropped.
- `pipeline_observation.invocation_id`, `rule_proposal.invocation`, `forge_proposal_revision.invocation`
  get foreign keys to `ai_invocation` (`RESTRICT`: invocations are never deleted, only their text is
  cleared), added `NOT VALID`, dangling ids cleared, then validated.
- `ai_invocation.conversation_id` keeps no foreign key on purpose (the audit outlives the
  conversation) and says so, as now.
- `forge_proposal.pull_request` duplicates `forge_pull_request.number`: dropped; the proposal's pull
  request is read from `forge_pull_request`.
- `forge_proposal.depends_on`, a JSON list of proposal ids: a `forge_proposal_dependency(proposal,
  depends_on)` table with foreign keys both ways.
- `kept_graph`, `_changed`'s drawing branch and keep's drawing validation are legacy (every draft has
  a build since `a7c4e9d21b58`): deleted. The migration first marks any draft still without a build as
  not kept (`kept_at = NULL`), so it can never read as up to date.
- `kept_runs` has one computation (the review found two: `pipeline.emitted.runs` and
  `Bundle.in_directory(out).identity`).

### 4. Links held in settings JSON

- Model connections are named by their `name` inside `installation_setting` JSON, with the same
  rename loss as places. Same rule: the name is fixed once made, the label is the rename, and a
  connection in use by a task cannot be removed (refused with the tasks named).
- A cloud folder in `analysis_data.folders` names its Wiener source by the source's name, not by
  matching its URI at use time.

### 5. Copies that are snapshots (named, not changed)

`run.executor` (the place's kind when sent), `run_artifact.name` (the analysis's name when sent),
`run.phase` and the projected columns (the fold of `run_event`, one writer). Screens show Mendel's
current name.

## The draft's identity columns, each with its reason

| column | identifies | used by |
|---|---|---|
| `build_identity` | the build now | the listing compares without loading the build |
| `kept_build` | the build when kept | *changed since kept* |
| `kept_digest` | the `pipeline.yml` written | the listing summary's cache (#562), learned-rule proposals |
| `kept_runs` | what that file runs | whether the kept file is the one a run ran |
| ~~`kept_graph`~~ | ~~the drawing when kept~~ | legacy, deleted (decision 3) |

## Non-goals

Keeping compatibility with runs from before #536; cross-database foreign keys (impossible; the
analysis id is said to be unenforceable across services).

## Cost

About three days. Migrations on both databases, an upload contract across Mendel, the browser and
Wiener, a runner table behind the settings store, the Mendel clean-ups. Each guarantee with a test
that fails without it; migrations tried on a copy of the dev data first.
