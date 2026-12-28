# Maintainability audit: Comeni Labs (2026-12-27)

The code is in good shape where the last three audits worked: kinds are classes, the engine is
data-driven, and the tier-4 review rules are pinned by tests that killed every mutant tried. What
is left sits at the edges where processes meet: the API and the worker, the job queue and the AI
turn, the compiler and the launcher, the saved file and the server that reads it. Each edge has a
silent failure. Do first: make Cancel work, stop AI turns from running on after they are said to
have failed, and run the five Nextflow behaviour tests in CI. Then give each place to run its own
container runtime, before the cluster case studies and the faster-runtime work.

## Do first

### 1. Make Cancel work on a started run
- **Where:** `packages/wiener-api/src/wiener_api/services/verbs.py:66-74`, `services/launcher.py:449`,
  `routes/runs.py:891-915`, `docker-compose.yml` (wiener-api, wiener-worker)
- **Problem and evidence:** the cancel route runs in the API container and compares its hostname
  with `run.pid_host`, which the worker set to its own. Live: `4bdb21450f16` (api) against
  `28a5efa0ffce` (worker), so every started run is refused with 409. The two containers also have
  separate PID namespaces, so matching hostnames would only make it signal the wrong pid. A run
  orphaned by a worker restart is not ended at start (only LAUNCHING runs are); it reaches LOST
  hours later and is then refused as ended. `test_cancel.py` always uses one host. The how-tos for
  AWS and clusters promise cancel works. A queued or starting run (no pid) does cancel.
- **What gets easier:** stopping a wrong case-study run. Certain for every started run today.
- **Change:** Move Function: run `verbs.cancel` in the worker (an arq job, short timeout or its
  own queue so a long upload does not delay it). Do not add a shared hostname. Optionally, at
  worker start, end RUNNING runs from another host with no live pid, and stop their containers.
- **Trade-off:** cancel becomes asynchronous; with several worker replicas, a job could reach the
  wrong one (a queue per host, later).
- **Effort, risk and tests first:** small to medium. Test first: a route-level cancel where the API
  host differs from `pid_host`, expected to succeed through the worker path (fails today). Then one
  Compose walk.

### 2. Stop an AI turn from running on after it is said to have failed
- **Where:** `packages/mendel-agent/src/mendel_agent/ai_worker.py:37,45`,
  `conversation.py:186-192 (set_state), 509-523 (sweep), 539-543`, `mendel_api/jobs.py:98-106`
- **Problem and evidence:** the AI job keeps arq's default `max_tries=5` (every Mendel job sets 1,
  with a reason), so `docker compose up --build` mid-turn re-runs the turn from the person's words
  while its first changes stay applied. arq's 900 s timeout cancels only the coroutine; the
  `to_thread` turn keeps calling the model, writing decisions and holding the conversation's lock.
  Sweep then marks it FAILED, and `set_state` has no state guard, so the thread later overwrites
  FAILED with ANSWERED. A Redis blip also reads as "not running", and sweep fails a live turn.
- **What gets easier:** trusting the turn record during case studies (a slow local model, or a
  restart). Predicted; the provenance record is what breaks.
- **Change:** in this order: `max_tries=1` on the AI job; a deadline below `job_timeout` checked
  between steps that ends the turn coded; `set_state` refuses to move a turn that is no longer
  PENDING; then `running()` as yes/no/unknown, with sweep skipping unknown. Drop "settle pending
  turns at start": sweep plus Retry's `changed_something` rule already do it.
- **Trade-off:** a turn interrupted by a deploy needs a manual Retry.
- **Effort, risk and tests first:** small. Tests: the AI worker declares `max_tries=1`; an expired
  deadline ends the turn FAILED with no further model call; `set_state` will not overwrite FAILED.

### 3. Run the five Nextflow behaviour tests in CI
- **Where:** `.github/workflows/ci.yml:81-87`, `release.yml:79-82`; `tests/emit/test_samplesheet.py:111,143,185`,
  `packages/mendel-compiler/tests/test_gates.py:54,72`
- **Problem and evidence:** they skip without Nextflow and are not marked slow. PR CI runs
  `make check` before installing Nextflow; release does not install it; nightly runs only `-m slow`.
  Locally: with Nextflow 22 passed, without it 17 passed and 5 skipped. One is the `S1$(id -u)`
  injection regression; no other test runs `_safe_names` for real.
- **What gets easier:** changing the samplesheet pattern during case studies without unsafe names
  reaching scripts again. Predicted.
- **Change:** install Nextflow before `make check` in `ci.yml` and `release.yml`; add a
  `COMENI_REQUIRE_NEXTFLOW` switch like `COMENI_REQUIRE_DB` so a later reorder fails instead of
  skipping.
- **Trade-off:** about 20 s and a JVM per CI leg.
- **Effort, risk and tests first:** trivial; safe now (the tests already pass).

## Plan

### 4. Give each place to run its own container runtime (before cluster case studies)
- **Where:** `packages/wiener-api/src/wiener_api/settings.py:43`, `services/launcher.py:147`,
  `runners/ssh.py:48-53,112-113`, `runners/azure.py:72-73`, `runners/base.py:78-83`,
  `mendel_compiler/emit.py:1334-1343`
- **Problem and evidence:** one free-string `WIENER_CONTAINER_PROFILE` is appended to every
  runner's `-profile`, so an SSH cluster run gets `-profile docker`; clusters usually have
  Singularity or Apptainer. Setting it to `singularity` for the cluster breaks local runs. A typo or
  `apptainer` passes every check and fails at Nextflow launch. No test ties Wiener's profile names
  to the emitted `profiles {}` block (`test_azure_batch_runner.py:106` compares the setting with
  itself). No `apptainer` profile exists, though nf-core modules check for it.
- **What gets easier:** a case study on a lab cluster, and the planned faster runtime getting a
  per-place seam. Predicted; the cluster walk (#645) would hit it.
- **Change:** Move Field: a `runtime` on each runner's config, defaulting to the install value and
  read by the launcher; the setting becomes a closed choice; a contract test that every runner
  profile and allowed runtime appears in `emit_config`'s `profiles {}` block; add `apptainer`.
  Not a shared RUNTIMES registry the emitter loops over: the emitted profiles are inside every kept
  pipeline's digests either way, and conda or shipped binaries are not just a profile name. The
  run.sh, readme and gate `docker` literals are the download's Docker path by design; leave them.
- **Trade-off:** one more field per place to run; a new emitted profile moves the digests.
- **Effort, risk and tests first:** medium. Tests first: the contract test; an SSH runner set to
  singularity launches with `-profile singularity`; an unknown runtime is refused.

### 5. Refuse an unreadable pipeline at upload instead of running it with an empty run sheet
- **Where:** `packages/wiener-api/src/wiener_api/services/artifacts.py:81-84, 103-121, 169-240`,
  `comeni_core/artifact/pipeline.py:650-669`
- **Problem and evidence:** `pipeline_of` returns `None` on any exception, so a `pipeline.yml`
  from another schema version, or with one unknown field, is read as "no pipeline". Probed: a
  version-12 bundle with altered tool code was admitted, its run sheet came out
  `('direct', [])` (it should be a samplesheet), and the MW0109 drift check was skipped. The schema
  went from 6 to 11 in ten weeks. MW0109 catches drift, not deliberate tampering.
- **What gets easier:** the next schema bump, without old uploads silently running wrong.
  Predicted, on a path already taken six times.
- **Change:** decide once, in `admit`: a file that exists but cannot be read is refused with
  MD0207's own message; readers keep `None` only for "no pipeline.yml".
- **Trade-off:** bundles saved by 0.0.3 or earlier (schema 10), accepted today, would be refused at
  upload. (Corrected 2026-12-28: 0.0.4 already wrote schema 11. Decided: upgrade, a step per
  version; plan B Task 1.)
- **Effort, risk and tests first:** small. Tests first: a version+1 bundle and an unknown-field
  bundle are refused (both admitted today); an off-version file never yields `('direct', [])`.

### 6. Give "who answered a decision, and with what" one owner (a latent crash)
- **Where:** `comeni_core/plan/decision.py:97-193`; `mendel_resolver/replay.py:105-110, 109, 117, 144, 182`;
  `proposals.py:86-97, 124`; `resolve.py:180, 214, 388, 515-524`; `mendel_compiler/pipeline_file.py:215`;
  `comeni_core/artifact/pipeline.py:953, 963`; `comeni_report/facts.py:217-221`
- **Problem and evidence:** three different source rules (replay says HUMAN or RESOLVER, the report
  says MODEL for the same record). They agree only because both writers of `model_override` also
  set `chosen` to it; nothing enforces that. And `FactDecision` has no `human_override`, yet
  several sites read it directly: probed, `stale_reasons` and `orphaned` raise `AttributeError` on a
  pipeline with a fact decision. The API path writes those (#338), so `mendel emit`, `publish` and
  `upgrade` would crash on such a pipeline.
- **What gets easier:** adding an agent override path, and keeping provenance consistent.
- **Change:** Extract Method: `answer`, `source` and `by_person` on the decision base
  (`FactDecision` → None, RESOLVER, False), and route every reader through them.
- **Trade-off:** behaviour on a core data model.
- **Effort, risk and tests first:** small to medium. Tests first: a pipeline with a fact decision
  goes through stale_reasons and orphaned (crashes today); a record with model_override ≠ chosen
  reads the same in replay, proposals and the report.

### 7. Back up before migrating
- **Where:** `docker-compose.yml:164,390`, `ops/compose/prod.yml:34`, `tools/consolidate_postgres.py`,
  `docs/how-to/install.md`, `mendel-api/migrations/versions/a8c2d6e4b053_decision_authority_cutover.py:3-4`
- **Problem and evidence:** every API start runs `alembic upgrade head`; about 25 downgrades refuse
  ("restore a verified backup"), and one migration's own docstring requires a backup first. There is
  no backup or restore command or upgrade page; the only dump tool is for the one-off consolidation
  and carries its legacy two-server assumptions.
- **What gets easier:** upgrading with real case-study data. Predicted.
- **Change:** host-side `make backup` / `make restore` (a single-server mode extracted from the
  consolidation tool's fingerprint and archive helpers), run by `make dev`/`make prod` before
  migrating; or have the container refuse to migrate without a fresh backup marker. An Upgrade
  section in `install.md` that links to one home for the procedure.
- **Trade-off:** one more step and disk for dumps (which hold sample-derived facts).
- **Effort, risk and tests first:** medium. Test: backup → restore → fingerprint round trip.

## When you are next in there

- **Ingest refusals:** a refused Nextflow event is an unhandled 500 with nothing on the run
  (probed: unknown kind or status → 500; an unknown field is accepted). Return 422 with the coded
  message, log and count it. Separately, MW0112 at exit 0 ("stopped before it finished") should say
  the end was not heard: any lost `completed` gives that wrong sentence. A note on the run would be
  a new event kind, a protocol change for you to choose. `routes/ingest.py:26-33`, `launcher.py:474-497`.
- **Undo drops a want's `states_order`:** reproduced (order 0 → None after undo). `_FIELDS["want"]`
  lacks it; three functions copy it by hand. Fix: name the provenance columns (`because`, `heard`,
  `heard_seq`, audit columns) explicitly and derive decision fields from the rest. Do not carry
  `because` forward: it is the AI's reason, and an undo is the person's. The six family tables are a
  fair consolidation later. `services/decisions.py:750-760, 861, 875, 888, 1196-1231`.

## Unresolved (not verified)

- **Schema bumps touch ~39 files:** fixture folder `saved-pipeline` and literal `version: 11` in
  Python, TypeScript and JSON tests; a version-free fixture name and `SCHEMA_VERSION` in tests.
- **Tests pin live registry content:** `tests/emit/test_counts.py:17-24`, `test_digest.py`, the
  saved-pipeline fixture, the report golden; each registry release needs re-pins and there is no
  `make fixtures`.
- **Only one starter is stub-run** (`examples/rnaseq.yml`); new tools are checked statically only.
  One starter per case study, each stub-run nightly.
- **Tenant lookup:** `settings.lab_id` read 85 times in wiener-api, the run-or-404 lookup repeated
  ~18 times in `routes/runs.py`; a FastAPI dependency would own it. Mendel has none; the docstrings
  promising "nothing else moves" are wrong. Only matters for a hosted install.
- **Dead code:** `mendel_api/services/decision_migration.py` and its tool (an October cutover).

## Considered and rejected

- Undo "loses `because`": `because` is provenance and an undo is the person's (tested); carrying it
  would misattribute the AI's reason.
- A shared worker hostname to fix Cancel: the PID namespaces differ, so it would signal the wrong pid.
- Ingest refusing unknown fields: they are ignored (`extra="ignore"`).
- A RUNTIMES registry the emitter loops over: moves the digest change, does not remove it.
- The `k8s` profile as dead code: kept on purpose for downloaded pipelines.

## Leave alone

Runner `KINDS` and the `Runner` template method; the data-driven engine (no tool names in
branches); the tier-4 rules (mutant-killed); `resolve.py` ↔ `router.py` (guarded);
`materialise.py` ↔ `pipeline.py` (builder and model); migration_data `*_v1.py`; raising downgrades
before 0.1; the Mendel worker's job list; `launcher.py:425`'s broad except; `COMENI_REQUIRE_DB`.

## Noticed in passing

- **The tests sub-auditor wiped the shared test databases `mendel` and `wiener` on port 5442**
  (other worktrees' defaults; not your development database), running tests without the isolated
  settings. Any worktree using them needs `make test-db` again.
- A misspelled environment variable is ignored silently (`WIENER_API_TOKN=x` leaves the token empty).
- A non-integer `COMENI_AI_MAX_CONCURRENT_JOBS` crashes startup without naming the variable.
- Production does not inject Wiener's token through nginx (`WIENER_PROXY_AUTHORIZATION: ""`); keep
  it that way for any hosted config.

## Coverage and limits

- Tests before the audit: `make check` 5,069 passed, 9 skipped; vitest 758 passed. Working tree
  unchanged before and after.
- One sub-auditor per category (you chose 1); all four categories covered; no agent failed.
- Nine findings verified by fresh agents (two confirmed, seven revised); the five above under
  Unresolved were not verified.
- Not examined: the frontend beyond grep, the forge flow, the agent's tools and prompts, SSH session
  failure paths, gate jobs (possibly the same thread-timeout issue as #2), AWS/Azure retries,
  telemetry, retention partial failures.

## After 0.0.6 (2026-12-28)

What 0.0.6 left open, and how each was closed:

- **The cluster form's Container runtime choice, seen in a browser.** Rendered against this
  branch's Mendel and Wiener on scratch ports (test databases, a scratch Redis) at 1440×900: the
  select sits beside **User**, offers *Same as this machine*, Docker, Podman, Singularity and
  Apptainer, and keeps a choice. AWS and Azure show no such field.
- **Task containers outliving a gone worker.** `wiener_api.services.containers` stops the
  containers with a mount inside a run's work folder (no label, so the emitted `docker.runOptions`
  stay the pipeline's); checked against real Docker. A worker that starts ends the runs it was
  running, whose head died with it, and stops their steps (MW0116); a cancel whose worker is
  gone asks a present worker to stop them. Only this host's runs are ended at start, which also
  fixes one worker ending another's starting runs.
- **Deferred minors, fixed:** one owner for "this host" (`control.host`); Resume repeats the
  recorded launch command; the `COMENI_REQUIRE_NEXTFLOW` hook's wiring is tested (and fails on a
  mutant); the decision's answer properties are typed; a YAML refusal names its line; an upload
  parses `pipeline.yml` once; the services stopped before a backup are read from Compose; wording
  in `pipeline.py` and the shared backup command.
- **Accepted, not changed:** `owner()` is read without a lock (pre-existing; a 409 that a retry
  clears); events after a failed turn's end (the deadline now ends the turn before arq's timeout,
  which removes the overlap); one plan A commit mixes two tasks (history); Podman on SELinux hosts
  is a documented limit in the cluster guide, untried.
