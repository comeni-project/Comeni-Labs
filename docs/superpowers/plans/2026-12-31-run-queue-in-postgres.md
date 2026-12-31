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
- [ ] Test in `comeni-core/tests`: a refusal raising `IllegalValue` stops the write; the stored value is unchanged.
- [ ] `Installation(..., refusals: Mapping[str, Callable[[object], None]])`, called in `put` with the checked value.

### Task 2: no removing a place with unfinished runs
- [ ] Test: removing a runner with a queued run is refused naming it; with only ended runs it saves.
- [ ] `services/installation.py` wires `refusals={RUNNERS.key: places_in_use}`.

### Task 3: claim the next run
- [ ] Tests: `repository.next_claimable(session, lab_id, full)` oldest first, skipping places in `full`;
      `launcher.claim_next(host, slots_free)` marks it launching with `pid_host`; Postgres test: two
      sessions claim two different runs.
- [ ] Split `launch` into `_claim` + `launch_claimed(run)`; `launch(run_id)` keeps both.

### Task 4: the worker's claim loop
- [ ] Tests: submit queues nothing in Redis; the loop launches a queued run; `end_interrupted`
      ends only this host's launches.
- [ ] `worker.claim_loop(ctx)` started in `on_startup`; delete `launch_job`, `requeue_queued`, the enqueue.

### Task 5: runs at once
- [ ] Tests: a place at its limit is skipped; unset is no limit.
- [ ] `Runner.at_once` from a config field `at_once` on remote kinds; this computer's from the new
      setting `running.at_once_here`.

### Task 6: launching with no owner present
- [ ] Test: the heartbeat ends a launching run whose owner is absent past lost-after; present owner, untouched.

### Task 7: presence and the queue on Home
- [ ] `RunnersPage.worker: bool | None`; Home's strip says *No worker is running* when runs wait and none is;
      a place's card says *2nd in the queue*. Regenerate the client.

### Task 8: tidy and check
- [ ] Wiener's Postgres tests remove their rows. Clicking outside the list clears Home's selection.
      Guard-ledger rows, `make check`, browser check, commit.
