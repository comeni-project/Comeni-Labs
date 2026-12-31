# Run queue in Postgres Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Runs wait in the run table and workers claim them with `SKIP LOCKED`; nothing about a
run's waiting lives in Redis.

**Architecture:** `wiener-api` only, plus one hook in `comeni-core`'s settings and Home's words.

**Tech Stack:** SQLAlchemy on Postgres (SQLite in the suite), arq for the remaining messages.

**Spec:** `docs/superpowers/specs/2026-12-31-run-queue-in-postgres-design.md`

## Global Constraints

- Screen words: *run*, *step*, *in the queue*; never *job* or *task*.
- No switch on a runner's kind name; a limit is the runner's own answer.
- Replaced code is deleted: `launch_job`, `requeue_queued`, the submit route's enqueue.

## Review Focus

- Two workers claiming at once take different runs (Postgres).
- A full place is skipped and the next place's run is claimed.
- A worker restart ends only launches it claimed.
- Removing a place with only finished runs is allowed.
- A run on a removed place still launches into a clear failure, never waits.

---

### Task 1: a refusal hook on Installation
- [x] Test in `comeni-core/tests`: a refusal raising `IllegalValue` stops the write; the stored value is unchanged.
- [x] `Installation(..., refusals: Mapping[str, Callable[[object], None]])`, called in `put` with the checked value.

### Task 2: no removing a place with unfinished runs
- [x] Test: removing a runner with a queued run is refused naming it; with only ended runs it saves.
- [x] `services/installation.py` wires `refusals={RUNNERS.key: places_in_use}`.

### Task 3: claim the next run
- [x] Tests: `repository.next_claimable(session, lab_id, full)` oldest first, skipping places in `full`;
      `launcher.claim_next(host, slots_free)` marks it launching with `pid_host`; Postgres test: two
      sessions claim two different runs.
- [x] Split `launch` into `_claim` + `launch_claimed(run)`; `launch(run_id)` keeps both.

### Task 4: the worker's claim loop
- [x] Tests: submit queues nothing in Redis; the loop launches a queued run; `end_interrupted`
      ends only this host's launches.
- [x] `worker.claim_loop(ctx)` started in `on_startup`; delete `launch_job`, `requeue_queued`, the enqueue.

### Task 5: runs at once
- [x] Tests: a place at its limit is skipped; unset is no limit.
- [x] `Runner.at_once` from a config field `at_once` on remote kinds; this computer's from the new
      setting `running.at_once_here`.

### Task 6: launching with no owner present
- [x] Test: the heartbeat ends a launching run whose owner is absent past lost-after; present owner, untouched.

### Task 7: presence and the queue on Home
- [x] `RunnersPage.worker: bool | None`; Home's strip says *No worker is running* when runs wait and none is;
      a place's card says *2nd in the queue*. Regenerate the client.

### Task 8: tidy and check
- [x] Wiener's Postgres tests remove their rows. Clicking outside the list clears Home's selection.
      Guard-ledger rows, `make check`, browser check, commit.

## Deviations

- `end_interrupted` already skipped another host's runs; the defect was that a launch had no
  host until its process started. The claim now writes `pid_host`, and the guard claims as one
  worker and restarts as another.
- A place's limit is a choice (No limit, 1, 2, 4, 8, 16, 32), not a number: a number setting
  needs a number as its default. It comes last in each place's form.
- Wiener's current Postgres tests leave nothing behind (100 runs before and after the suite); the
  95 stuck rows were history, removed once from the test database.
- `format.ts` gained `sizeParts` and `usedOf`: Home's card had written units by hand.
- Legacy `launch_job` messages still in a Redis after the upgrade are left to arq, which logs
  them as an unknown function; their runs are claimed from the table.
