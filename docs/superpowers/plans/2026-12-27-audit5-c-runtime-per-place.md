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

**Spec:** [the audit 5 report](../../notes/audit-5-maintainability.md), Plan item 4. **A short design must be agreed before Task 1** (see
Decisions); this plan is its argument.

## Global Constraints

- New places to run = config + runner class + `KINDS` entry; no provider branching.
- The emitted profiles are inside every kept pipeline's digest: a new profile moves digests once; record it in CHANGELOG.
- The download's `run.sh`, readme and gate `docker` literals are the Docker path by design; leave them.
- `make verify` after Task 3 (compiler emission changes).

## Decisions needed before starting

- **The enum:** `docker`, `podman`, `singularity`, `apptainer` (recommended; matches nf-core's
  module checks). Conda and shipped binaries are not a profile name and belong to the faster-runtime
  design, not this enum.
- **Where the runner's runtime is set:** in the place-to-run form (the browser reads the allowed
  values from the API) or only in config files for now. Recommended: the API serves the values;
  the form adds a select.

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

- [ ] **Step 1: Write the failing test** `test_an_unknown_container_profile_is_refused_at_start` (`WIENER_CONTAINER_PROFILE=apptainr`). Expected: FAIL (accepted as a string).
- [ ] **Step 2: Implement** the enum and the typed setting.
- [ ] **Step 3: Run** `eval make check $TRUTH`; commit `feat(core): container runtimes are a closed list`.

### Task 2: Each runner carries its runtime

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/runners/base.py:78-83`, `runners/ssh.py:48-53,112-113`, `runners/azure.py:72-73`, the local and AWS runners, `services/launcher.py:147`
- Modify: the place-to-run API schema and `make client`; the form, if Decision 2 says so
- Test: `packages/wiener-api/tests/test_runners.py`, `test_ssh_runner.py`, `test_azure_batch_runner.py:106`

**Interfaces:**
- Produces: `Runner.runtimes: ClassVar[frozenset[Runtime]]` (what the kind supports) and `config.runtime: Runtime | None`; `Runner.profile() -> str` returns the `-profile` value; the launcher calls only `profile()`.

- [ ] **Step 1: Write the failing tests:** `test_an_ssh_runner_set_to_singularity_launches_with_that_profile`; `test_a_runner_without_a_runtime_uses_the_install_default`; `test_azure_refuses_a_runtime_it_cannot_run`. Replace `test_azure_batch_runner.py:106`'s self-comparison with an assertion on `profile()`.
- [ ] **Step 2: Run them.** Expected: FAIL (every runner gets the install value).
- [ ] **Step 3: Implement (Move Field)**; delete the launcher's direct read of the setting.
- [ ] **Step 4: Run** `eval make check $TRUTH`; commit `feat(wiener): each place to run says which container runtime it has`.

### Task 3: Wiener's names and the emitted profiles agree

**Files:**
- Modify: `packages/mendel-compiler/src/mendel_compiler/emit.py:1334-1343` (`emit_config`'s `profiles {}`; add `apptainer`, generated from `Runtime`)
- Test: `tests/contracts/test_runtime_profiles.py`

- [ ] **Step 1: Write the failing test** `test_every_runtime_and_runner_profile_is_in_the_emitted_config`: emits `examples/rnaseq.yml`'s config and asserts each `Runtime` value and each runner kind's extra profile (e.g. `awsbatch`, `k8s` kept on purpose) names a block. Expected: FAIL (`apptainer` missing).
- [ ] **Step 2: Implement:** the runtime profiles are written from `Runtime`; executor profiles stay as they are.
- [ ] **Step 3: Run** `eval make check $TRUTH`, then `make verify`; re-pin digests (`make fixtures` if plan B landed); CHANGELOG notes the digest move.
- [ ] **Step 4: Commit** `feat(compiler): an apptainer profile, and the profiles agree with Wiener`.

### Task 4: An older pipeline asked for a runtime it lacks

**Files:** `services/launcher.py`; `diagnostics.yml` (new MW code)

- [ ] **Step 1: Write the failing test** `test_a_pipeline_without_the_asked_profile_is_refused_before_launch` (a kept pipeline whose `nextflow.config` has no `apptainer` block, runner set to apptainer). Expected: FAIL (Nextflow launch error later).
- [ ] **Step 2: Implement** a check of the bundle's config before launch; coded refusal names the runtime and suggests rebuilding.
- [ ] **Step 3: Run** `eval make check $TRUTH`; commit `fix(wiener): a runtime the pipeline cannot use is refused before launch`.

### Task 5: Close

- [ ] Docs: the place-to-run how-tos for clusters name the runtime field; `make verify`; `code-health`; one fresh whole-branch review; the cluster walk (#645) when a cluster is available.
