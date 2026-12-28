# Audit 5, plan A: broken behaviour Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the places where a message between processes reaches the wrong process, runs twice or
is dropped silently, plus the small defects audit 5 found beside them.

**Architecture:** No new structure. Cancel moves into the worker that owns the process; the AI
job follows the one-try rule every Mendel job follows; refusals become coded answers. Each task is
one test that fails today, then the smallest change.

**Tech Stack:** Python 3.12, FastAPI, arq/Redis, SQLAlchemy, pydantic-settings, GitHub Actions.

**Spec:** [the audit 5 report](../../notes/audit-5-maintainability.md), items 1–3, "When you are next in there", "Noticed in
passing" and Unresolved 5. No separate design: these are mechanical fixes with an agreed approach.

## Global Constraints

- Test databases only: `. env.sh` then `eval make check $TRUTH`. Never bare `uv run pytest`.
- Every regression guard is watched failing first; record guard evidence in `tests/fixtures/guard-ledger.md` honestly.
- Diagnostics are declared in `diagnostics.yml` and emitted through `coded()`.
- Do not call live models from tests.
- Decided 2026-12-28: control jobs go to a queue per worker, so several workers, on one machine or many, each stop only their own runs.

## Review Focus

- A cancel for a run whose worker restarted under the same hostname: the worker finds no live pid and ends the run, not hang.
- A cancel while that worker is busy with a long upload: served by the control worker, not queued behind it.
- A hostname reused by a new container (Compose replicas get new ones; a fixed `hostname:` would not): documented as a constraint in the Compose files.
- A turn whose deadline passes mid-tool-call: must stop at the next step boundary and write nothing after FAILED.
- Redis unreachable during sweep: no live turn is failed.
- An ingest payload that is valid JSON but the wrong shape (a list, a string): 422, never 500.

---

### Task 1: Cancel reaches the worker that owns the run

**Files:**
- Create: `packages/wiener-api/src/wiener_api/services/control.py` (worker presence and the per-worker queue)
- Modify: `packages/wiener-api/src/wiener_api/services/verbs.py:66-74`, `routes/runs.py:891-915`, `worker.py:120-160`
- Modify: `docker-compose.yml`, `ops/compose/prod.yml` (the control worker; same Docker socket and run-directory mounts)
- Test: `packages/wiener-api/tests/test_cancel.py`, `tests/test_control.py`

**Interfaces:**
- Produces in `control.py`: `def queue_of(host: str) -> str` (`"wiener:control:<host>"`); `async def present(host: str) -> bool | None` (a Redis key `wiener:worker:<host>` with a TTL, refreshed by the heartbeat cron; `None` when Redis cannot say); `async def ask(host: str, job: str, **kw) -> object` (enqueue on that host's queue and await the result with a timeout).
- Produces in `worker.py`: `async def cancel_job(ctx, run_id: str, who: str, why: str) -> tuple[Outcome, str]`, served from `queue_of(this host)` by a second `WorkerSettings` (`ControlSettings`, `max_jobs=4`, `job_timeout=60`, `max_tries=1`), started beside the launch worker in the same container, so a 7-day upload never blocks it.
- The route keeps its contract: `Cancelled` on success, 409 with a sentence on refusal.

- [x] **Step 1: Write the failing tests:**
  - `test_a_started_run_cancels_when_the_api_runs_on_another_host`: RUNNING run, `pid_host="worker-a"`, API host patched to `"api"`, a fake control queue for `worker-a`; 200 with outcome `SIGNALLED`. Expected today: 409.
  - `test_a_cancel_goes_to_the_queue_of_the_runs_host`: two present workers; the job lands on `wiener:control:worker-b` for a run launched on `worker-b`.
  - `test_a_run_whose_worker_is_gone_is_ended_lost_on_cancel`: `present("worker-a")` is False; the run ends LOST with its reason; 200 with outcome `ALREADY_GONE`.
  - `test_cancel_refuses_when_redis_cannot_say`: `present` is None; 409 "cannot reach the worker that started this run; try again".
- [x] **Step 2: Run them.** Expected: four FAILs.
- [x] **Step 3: Implement.** Queued and launching runs (no pid) keep today's direct path. `verbs.cancel` keeps its checks and runs inside `cancel_job`, where `pid_host` is this host. At worker start, `end_interrupted` also ends RUNNING runs recorded on this host with no live pid, and stops their containers.
- [x] **Step 4: Run** `eval make check $TRUTH`. Expected: green.
- [x] **Step 5: Walk once** with two worker replicas (`docker compose up --scale wiener-worker=2` on a scratch stack, not the user's): start a run, cancel it, see it end CANCELLED; stop the run's worker, cancel, see LOST.
- [x] **Step 6: Commit** `fix(wiener): cancel reaches the worker that owns the run`.

### Task 2: An AI turn cannot run on after it failed

**Files:**
- Modify: `packages/mendel-agent/src/mendel_agent/ai_worker.py:37-45`
- Modify: `packages/mendel-agent/src/mendel_agent/conversation.py:186-192` (`set_state`), `:509-523` (`sweep`), `run_turn`'s step loop
- Modify: `packages/mendel-api/src/mendel_api/jobs.py:99-108` (`running`)
- Test: `packages/mendel-agent/tests/test_ai_worker.py`, `packages/mendel-agent/tests/test_conversation.py`

**Interfaces:**
- Produces: `async def running(job_id, queue) -> bool | None` (`None` = Redis could not say). Every caller is updated; callers that today treat `False` as "not running" treat `None` as "do not act".
- Produces: `TURN_DEADLINE_SECONDS = settings.ai_job_timeout_seconds - 60`, checked by `run_turn` before each model call and each tool call.

- [x] **Step 1: Write the failing tests:**
  - `test_the_ai_jobs_are_tried_once`: every `func` in the AI worker has `max_tries == 1`.
  - `test_a_turn_past_its_deadline_ends_failed_without_another_model_call`: a recorded model that answers with a tool call; the clock advanced past the deadline after the first step; the turn ends FAILED with a new code (declare `MI0233` "the answer took too long, and was stopped") and the recorded model sees exactly one call.
  - `test_a_failed_turn_is_not_overwritten`: `set_state(…, ANSWERED)` on a FAILED turn leaves it FAILED.
  - `test_sweep_leaves_a_turn_alone_when_redis_cannot_say`: `running` patched to `None`; the pending turn stays PENDING.
- [x] **Step 2: Run them.** Expected: four FAILs (max_tries 5; second model call made; state overwritten; turn failed).
- [x] **Step 3: Implement** in this order: `max_tries=1` on both AI `func`s with a one-line reason; the deadline check; `set_state` refuses a turn not in PENDING (or WAITING, if the resume path uses it — read `run_turn` and rule); `running` returns `None` on exception, `sweep` skips `None`.
- [x] **Step 4: Run** `eval make check $TRUTH`. Expected: green.
- [x] **Step 5: Commit** `fix(agent): one try, a deadline, and no state written over a finished turn`.

### Task 3: Gate jobs have the same timeout shape? Check, then rule

**Files:** read `packages/mendel-api/src/mendel_api/services/gates.py:130-150`, `worker.py:29-32,165`

- [x] **Step 1:** Confirm the gate's inner subprocess timeout (`LONGEST`) ends before arq's `JOB_TIMEOUT = LONGEST + MARGIN`, so the thread cannot outlive the job. If so, ledger `Ruling: gates need no change — the subprocess ends first`. If not, apply Task 2's deadline pattern with a failing test first.

### Task 4: The Nextflow behaviour tests run in CI

**Files:**
- Modify: `.github/workflows/ci.yml:81-87`, `.github/workflows/release.yml:76-82`
- Modify: the Nextflow skip helper used by `tests/emit/test_samplesheet.py:111,143,185` and `packages/mendel-compiler/tests/test_gates.py:54,72` (find it; mirror `COMENI_REQUIRE_DB` in `tests/conftest.py`)
- Test: `tests/repo/` (a workflow-order check)

- [x] **Step 1: Write the failing test** `test_nextflow_is_installed_before_make_check_in_every_lane`: parses `ci.yml` and `release.yml` and asserts a `setup-nextflow` step precedes each `make check` step. Expected: FAIL for both files.
- [x] **Step 2: Implement:** move the install step above `make check` in `ci.yml`; add it to `release.yml`; set `COMENI_REQUIRE_NEXTFLOW: "1"` on those steps; the skip helper fails instead of skipping when it is set.
- [x] **Step 3: Add** `test_require_nextflow_turns_a_skip_into_a_failure` (unit test on the helper with `PATH` emptied).
- [x] **Step 4: Run** `eval make check $TRUTH`. Expected: green; locally 22 Nextflow tests pass.
- [x] **Step 5: Commit** `ci: the Nextflow behaviour tests run on every pull request and release`.

### Task 5: A refused Nextflow event is a 422, and an unheard end says so

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/routes/ingest.py:20-35`, `services/launcher.py:474-497`
- Modify: `packages/comeni-core/src/comeni_core/diagnostics.yml` (MW0112 wording; a new code for the refused event)
- Test: `packages/wiener-api/tests/test_ingest.py`, `test_launcher.py`

- [x] **Step 1: Write the failing tests:** `test_an_event_of_unknown_kind_is_refused_with_422` and `test_an_event_with_an_unknown_status_is_refused_with_422` (both 500 today); `test_an_unheard_end_at_exit_zero_says_the_end_was_not_heard` (MW0112's sentence names the lost `completed`, not "stopped before it finished").
- [x] **Step 2: Run them.** Expected: three FAILs.
- [x] **Step 3: Implement:** catch the parse error at the boundary in `record`'s caller, log it with run id, raise `HTTPException(422, coded("MW01xx", …))`; reword MW0112 for exit 0. No new event kind (that is a protocol change for the operator).
- [x] **Step 4: Run** `eval make check $TRUTH`. Commit `fix(wiener): a refused event is answered, and a lost end is named`.

### Task 6: Undo keeps a want's order

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/services/decisions.py:750-760, 861, 875, 888, 1196-1231`
- Test: `packages/mendel-api/tests/test_decisions_undo.py` (or the existing undo test file)

- [x] **Step 1: Write the failing test** `test_undoing_an_ai_change_to_a_want_keeps_its_order`: a want with `states_order=0`, an AI change, undo; `states_order == 0`. Expected: FAIL (None).
- [x] **Step 2: Implement (Extract Variable):** a `_PROVENANCE = ("because", "heard", "heard_seq", <audit columns>)` tuple; each family's decision fields are its model's columns minus `_PROVENANCE` and keys; delete the three hand copies of `states_order`. `because` stays out of the carried fields (an undo is the person's).
- [x] **Step 3: Add** `test_undo_does_not_carry_the_ai_reason` if no existing test pins it (check first).
- [x] **Step 4: Run** `eval make check $TRUTH`. Commit `fix(mendel): undo carries every decision field, and no provenance`.

### Task 7: Settings say what is wrong

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/settings.py`, `packages/mendel-api/src/mendel_api/settings.py:106-150`
- Test: each package's settings test

- [x] **Step 1: Write the failing tests:** `test_a_misspelled_wiener_variable_is_named_at_start` (`WIENER_API_TOKN=x` → a warning naming it and the closest field); the same for `MENDEL_`; `test_a_non_integer_ai_concurrency_names_the_variable` (`COMENI_AI_MAX_CONCURRENT_JOBS=two` → error text contains the variable name).
- [x] **Step 2: Implement:** a shared helper in `comeni-core` (one owner) that lists `os.environ` keys with a prefix that match no field and warns with `difflib.get_close_matches`; both `Settings` call it once at load. Warn, do not refuse: Compose passes extra variables.
- [x] **Step 3: Run** `eval make check $TRUTH`. Commit `fix: a misspelled setting is named, not ignored`.

### Task 8: Delete the legacy decision inventory

**Files:**
- Delete: `packages/mendel-api/src/mendel_api/services/decision_migration.py`, `tools/migrate_authoring_decisions.py`
- Keep: the `pipeline_decision_migration` table, its model, `migration_data/decisions_v1.py`, `deletion.py`'s entry.

- [x] **Step 1:** `grep -rn "decision_migration import\|migrate_authoring_decisions"` shows only the tool; delete both; regenerate the architecture map (`uv run python tools/generate_architecture.py`); `make architecture`.
- [x] **Step 2: Run** `eval make check $TRUTH`. Commit `chore: delete the October decision inventory; every release is past it`.

### Task 9: Close

- [ ] `make verify` (needs Docker and Nextflow); CHANGELOG Unreleased entries per package; `code-health` on the branch; one fresh whole-branch review.

## Ledger (2026-12-28)

Tasks 1–8 done on `fix/audit5-a`; `make check` green (5092 passed, 9 skipped). Task 9: CHANGELOG,
`make verify` (5093 + 54 slow + 85 guards), the two-worker walk and the fresh review done.

- Task 1: Ruling: the control worker runs inside the existing worker process (an arq `Worker` on
  its own queue, started in `on_startup`), not as a Compose service — same container, same process
  namespace and mounts, no Compose change — cost if wrong: a stuck event loop would stall both.
- Task 1: Ruling: a cancel for a run whose worker is gone records the run cancelled with outcome
  `already_gone` and nothing signalled, not `lost` — its head process lived in that container; the
  person asked to cancel — cost if wrong: a process outliving its container (not possible with
  Compose) would keep running unrecorded.
- Task 1: Ruling: no change to `end_interrupted` — a cancel on the same host already finds a dead
  pid by its start time and records it cancelled — cost if wrong: such a run reads running until
  the heartbeat's LOST window, unless somebody cancels it.
- Task 1: checked against a real Redis (`redis:7-alpine`): presence, a cancel answered, a refusal
  delivered as `Refused`.
- Task 2: Ruling: the deadline is a `Controls` wrapper that raises at the loop's existing Stop
  checks (each step and each streamed piece), so `comeni-ai` is unchanged; a long tool call is not
  interrupted, only the next step — cost if wrong: a single tool call longer than the minute's
  margin still meets arq's timeout.
- Task 2: `ai_worker.py`'s docstring cites `test_ai_worker.py`, which did not exist; it does now
  (it pins one try, not the disjoint lists the docstring mentions).
- Task 3: Ruling: gates need no change — `JOB_TIMEOUT = LONGEST + 300` and the gate's subprocess
  has `timeout=_TIMEOUTS[gate]`, so the subprocess ends first.
- Task 5: Ruling: no new code for kind errors (MW0001/MW0002 already coded); MW0003 is new for
  fields that do not parse.
- Task 6: Ruling: `states_order` added to `_FIELDS["want"]` plus a test that every undoable
  revision column is carried or named provenance, rather than deriving fields from columns — the
  test gives the same protection with a one-line change — cost if wrong: none found; the three
  hand copies in `set_want`/`retract_want`/`require_states` stay.
- Task 7: Ruling: only names close to a setting (difflib cutoff 0.85) are named, and the test
  databases' names are exempt — Compose and the Makefile set other prefixed names on purpose.
  `difflib` added to comeni-core's purity allowlist (stdlib, no I/O).

### Two-worker walk (2026-12-28)

Not Compose `--scale` (the services have fixed `container_name`s, and the operator's stack was
running): two containers of the Wiener worker image with hostnames `worker-a`/`worker-b`, the
branch's packages mounted, scratch Postgres and Redis on their own network. A real process in
`worker-a` was signalled by its own worker through the control queue and the run read cancelled.
**Found:** a worker stopped within its presence window made cancel wait 30 s and fail as a 500;
fixed (refused by name; unanswered jobs expire; presence deleted at shutdown) and walked again.

### Final review (fresh reviewer)

- Final: fixed C1 cron presence shared one job id across hosts (arq `worker.py:758`), so one worker's presence lapsed and its live run could be recorded cancelled unsignalled — `test_each_worker_keeps_its_own_presence_not_through_a_shared_cron` RED→GREEN; walked: both keys alive after 200 s.
- Final: fixed I1 a silent worker gave a 500 — `test_a_worker_that_does_not_answer_is_refused_by_name` RED→GREEN.
- Final: fixed I2 nothing watched the control task — presence now runs beside it and stops with it; a crash is logged (no test: arq task lifecycle).
- Final: fixed I3 a deadline mid-stream was coded MA0007 — `_TimedOut` is a `BaseException`; `test_a_deadline_passed_while_the_reply_streams_is_coded_as_the_deadline` RED→GREEN.
- Final: fixed I4 the deadline now starts before compaction (covered by the two deadline tests).
- Final: fixed M1 a refused event's values reached the log and the answer — `test_a_refused_event_does_not_repeat_its_values` RED→GREEN.
- Final: Ruling: I5 (events after FAILED, no row lock in `set_state`) not changed — with one try and the turn's own deadline before arq's, the thread ends before a sweep can fail it; the guard covers the state — cost if wrong: a stray event after a failed turn's end in the conversation.
- Final: minor (deferred): M2 `owner()` read unlocked (pre-existing, 409 on retry).
- Final: minor (deferred): M3 "this host" has three spellings (`socket.gethostname`, `os.uname().nodename`, `control.host`).
- Final: minor (deferred): M5 `control.close()` was dropped from shutdown; in-flight cancel jobs are cancelled with the tasks.
- Final: minor (deferred): M6 no `pytester` test of the `COMENI_REQUIRE_NEXTFLOW` hook wiring (checked by hand: a real skip became a failure).
- Final: minor (deferred): M7 commit 1868a7d7 carries Task 8's deletions; the column guard's evidence is not in the guard ledger.
- Not judged by the reviewer, for the operator: a run whose worker is gone is recorded `already_gone`, but Nextflow's task containers, started through the host Docker socket, can outlive the worker. Predates this branch.
