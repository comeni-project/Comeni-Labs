# Audit 5, plan C: a container runtime per place to run Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each place to run says which container runtime it has, Wiener asks Nextflow for that
profile, and a test holds Wiener's names equal to the profiles the compiler writes. This is the
seam the faster-than-Docker runtime will plug into.

**Architecture:** Move Field: `runtime` from the install-wide `WIENER_CONTAINER_PROFILE` onto each
runner's config, defaulting to the install value. The value is a closed enum owned by
`comeni-core`; the compiler's emitted `profiles {}` block and Wiener's launcher both read it.
Runners stay classes behind `KINDS`; nobody switches on a runtime name outside the enum's owner.

**Tech Stack:** Python 3.12, Pydantic v2, Nextflow 26.10.2 config profiles.

**Spec:** [the audit 5 report](../../notes/audit-5-maintainability.md), Plan item 4. Decisions below were made
with the operator; this plan is the design.

## Global Constraints

- New places to run = config + runner class + `KINDS` entry; no provider branching.
- The emitted profiles are inside every kept pipeline's digest: a new profile moves digests once; record it in CHANGELOG.
- The download's `run.sh`, readme and gate `docker` literals are the Docker path by design; leave them.
- `make verify` after Task 3 (compiler emission changes).

## Decisions (made 2026-12-28)

- **The runtimes:** `docker`, `podman`, `singularity`, `apptainer`. Conda and shipped binaries
  belong to the faster-runtime design, not this list.
- **The form shows it:** the API serves each kind's allowed runtimes; the place-to-run form shows a
  select with only those (Azure and AWS: Docker). Inspect it in a browser.

## Review Focus

- An existing saved place to run with no runtime field: reads as the install default.
- An SSH cluster set to `singularity` while the install default is `docker`: local runs still get docker.
- `WIENER_CONTAINER_PROFILE=apptainr` (typo): startup refuses, naming the allowed values.
- Azure Batch and AWS: only `docker` is meaningful; other values refused for those kinds.
- A pipeline built before `apptainer` existed, run with `apptainer`: refused with a coded message, not a Nextflow launch error.

---

### Task 1: One owner for runtimes

**Files:**
- Create or Modify: `packages/comeni-core/src/comeni_core/runtime.py` (`class Runtime(StrEnum)`)
- Modify: `packages/wiener-api/src/wiener_api/settings.py:43` (`container_profile: Runtime`)
- Test: `packages/wiener-api/tests/test_settings.py`

- [x] **Step 1: Write the failing test** `test_an_unknown_container_profile_is_refused_at_start` (`WIENER_CONTAINER_PROFILE=apptainr`). Expected: FAIL (accepted as a string).
- [x] **Step 2: Implement** the enum and the typed setting.
- [x] **Step 3: Run** `eval make check $TRUTH`; commit `feat(core): container runtimes are a closed list`.

### Task 2: Each runner carries its runtime

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/runners/base.py:78-83`, `runners/ssh.py:48-53,112-113`, `runners/azure.py:72-73`, the local and AWS runners, `services/launcher.py:147`
- Modify: the place-to-run API schema (allowed runtimes per kind) and `make client`; the place-to-run form (a select fed by the API; browser check at the intended viewport)
- Test: `packages/wiener-api/tests/test_runners.py`, `test_ssh_runner.py`, `test_azure_batch_runner.py:106`

**Interfaces:**
- Produces: `Runner.runtimes: ClassVar[frozenset[Runtime]]` (what the kind supports) and `config.runtime: Runtime | None`; `Runner.profile() -> str` returns the `-profile` value; the launcher calls only `profile()`.

- [x] **Step 1: Write the failing tests:** `test_an_ssh_runner_set_to_singularity_launches_with_that_profile`; `test_a_runner_without_a_runtime_uses_the_install_default`; `test_azure_refuses_a_runtime_it_cannot_run`. Replace `test_azure_batch_runner.py:106`'s self-comparison with an assertion on `profile()`.
- [x] **Step 2: Run them.** Expected: FAIL (every runner gets the install value).
- [x] **Step 3: Implement (Move Field)**; delete the launcher's direct read of the setting.
- [x] **Step 4: Run** `eval make check $TRUTH`; commit `feat(wiener): each place to run says which container runtime it has`.

### Task 3: Wiener's names and the emitted profiles agree

**Files:**
- Modify: `packages/mendel-compiler/src/mendel_compiler/emit.py:1334-1343` (`emit_config`'s `profiles {}`; add `apptainer`, generated from `Runtime`)
- Test: `tests/contracts/test_runtime_profiles.py`

- [x] **Step 1: Write the failing test** `test_every_runtime_and_runner_profile_is_in_the_emitted_config`: emits `examples/rnaseq.yml`'s config and asserts each `Runtime` value and each runner kind's extra profile (e.g. `awsbatch`, `k8s` kept on purpose) names a block. Expected: FAIL (`apptainer` missing).
- [x] **Step 2: Implement:** the runtime profiles are written from `Runtime`; executor profiles stay as they are.
- [x] **Step 3: Run** `eval make check $TRUTH`, then `make verify`; re-pin digests (`make fixtures` if plan B landed); CHANGELOG notes the digest move.
- [x] **Step 4: Commit** `feat(compiler): an apptainer profile, and the profiles agree with Wiener`.

### Task 4: An older pipeline asked for a runtime it lacks

**Files:** `services/launcher.py`; `diagnostics.yml` (new MW code)

- [x] **Step 1: Write the failing test** `test_a_pipeline_without_the_asked_profile_is_refused_before_launch` (a kept pipeline whose `nextflow.config` has no `apptainer` block, runner set to apptainer). Expected: FAIL (Nextflow launch error later).
- [x] **Step 2: Implement** a check of the bundle's config before launch; coded refusal names the runtime and suggests rebuilding.
- [x] **Step 3: Run** `eval make check $TRUTH`; commit `fix(wiener): a runtime the pipeline cannot use is refused before launch`.

### Task 5: Close

- [x] Docs: the place-to-run how-tos for clusters name the runtime field; `make verify`; `code-health`; one fresh whole-branch review; the cluster walk (#645) when a cluster is available.

## Ledger (2026-12-28)

Tasks 1–4 done on `fix/audit5-a` (one PR with plans A and B).

- Task 2: Ruling: only the SSH cluster config gets a `runtime` field (`Runtime | None`, the form's
  *Same as this machine* is empty); AWS and Azure Batch are Docker-only on `BatchRunner`
  (`runtimes = {DOCKER}`), so the form shows them no choice; this machine uses the installation's
  setting — the form is built from each kind's config fields, so no browser code changed. The
  form was checked by its tests and the recorded kinds, not inspected in a browser.
- Task 3: Ruling: the runtime profiles are written from `RUNTIME_SCOPE`, a table keyed by
  `Runtime` in `mendel_compiler.emit` (the Nextflow text is the compiler's); the contract test
  reads the emitted config and Wiener's `KINDS`. `podman` was added with `apptainer`, the
  operator's list. The config goldens joined `make fixtures`.
- Task 4: `launcher.offers_runtime` reads the bundle's `nextflow.config` (`bundle.CONFIG`, the one
  owner of the name) and refuses with MW0115 before anything is delivered; a bundle with no config
  (a tool's test) is not checked.

### Review (fresh reviewer, 2026-12-28)

- Final: fixed 1 the runtime check resolved the place before the existing `NoRunner` handling, so a run whose place was removed ended MW0111 with a traceback instead of MW0104 — the place is resolved once, before the check; `test_a_run_whose_place_was_removed_ends_with_the_place_gone` RED→GREEN.
- Final: fixed 2 the cloud's Docker was declared twice (`runtimes` and a `runtime` override) and the test read only the declaration — a kind with one runtime now has it (`Runner.runtime`), the override is gone, and `test_a_cloud_run_is_launched_with_docker_whatever_this_machine_uses` fails when that rule is removed (mutant checked); `test_azure_batch_runner` compares with docker, not the installation's value.
- Final: fixed minors: `WIENER_CONTAINER_PROFILE` read case- and space-insensitively (`test_a_runtime_written_with_capitals_or_spaces_is_read` RED→GREEN); stale emit comment; CHANGELOG codes attributed.
- Final: minor (deferred): Resume (`terminal.py`) uses the place's current runtime, not the one the run started with; `offers_runtime` relies on the emitter's four-space indent; podman on SELinux hosts may need `:Z` mounts; the form not inspected in a browser (no frontend code changed).

## Whole-branch review (fresh reviewer, 2026-12-28)

- Final: fixed 1 every `make dev`/`make prod` stopped the worker for the backup, killing running pipelines — `tools/backup.py before-upgrade` stops the writers and backs up only when a database holds data at a migration the code has moved past (`code_heads` read from the migration files); `test_only_a_database_behind_the_code_is_pending` and `test_the_code_has_one_newest_migration_per_database`.
- Final: fixed 2 three restarts pushed out the pre-upgrade backup — with backups taken only when a migration is pending, the newest three are the last three upgrades.
- Final: fixed 3 MW0115 refused only at launch — now an admission check (`RuntimeOffered`), so a submit is refused before the run is queued, and launch's re-admission keeps it; `launcher.offers_runtime` deleted.
- Final: fixed 4 two regexes read the emitted profiles — `bundle.declared_profiles` (brace depth, not layout) is the one reader, used by admission and by the compiler's contract test on `emit_config` output.
- Final: fixed 5 the new guard-shaped tests had no rows in `tests/fixtures/guard-ledger.md` — five rows added; the upgrade-chain and fixture-name guards were broken on purpose and seen to fail first.
- Final: fixed minors: CHANGELOG (codes attributed, package order, an upgrade note for MW0115 and the moved checksums); the runtime setting's help text is built from `Runtime`.
- Final: open for the operator: 6 the cluster form's **Container runtime** select is not inspected in a browser (no frontend code changed; it is generic from served fields).
- Final: minor (deferred): `admit` parses `pipeline.yml` twice at upload; `WRITERS` repeats Compose's service names; `pipeline.py`'s docstring uses "upgrade" for both the schema step and `mendel upgrade`.
