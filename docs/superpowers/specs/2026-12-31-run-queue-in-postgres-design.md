# The run queue in Postgres

Decided with the operator on 2026-12-31, after the queue audit and a look at how Airflow, Dagster,
Prefect, Galaxy and Celery handle waiting runs. Lands on `feat/settings-redesign` with the Home
dashboard, which reads these states.

## Why

Home showed 47 runs waiting on this computer and 2 on an AWS place that no longer exists. The audit
found the run's record (Postgres) and its launch job (Redis, through arq) are two writes nothing
keeps in step:

- submit commits `queued`, then asks Redis; a refused enqueue leaves the run waiting for ever;
- launch jobs carry no id, so a run can sit in Redis twice and nobody can ask where its job is;
- Redis keeps nothing across a restart, and only a worker restart queues the records again;
- only `running` can become lost: `queued` and `launching` never time out;
- a place can be removed while runs wait or go on it;
- worker presence is recorded in Redis and shown nowhere;
- Wiener's Postgres tests leave their rows in the test database.

## Decision

**The run table is the queue** (Galaxy's `db-skip-locked`): a worker claims the oldest `queued`
run that has room with `SELECT … FOR UPDATE SKIP LOCKED`, marks it launching in the same
transaction, and launches it. Submitting a run is one transaction; there is nothing to enqueue.
Redis stays for what is a message, not a record: a cancel sent to the worker holding a process,
fetching results, live log tails and worker presence.

## Goals

1. Submit writes the run and returns. No Redis call. A run is queued exactly when its row says so.
2. Each worker runs a claim loop: up to its launch slots (10, arq's old `max_jobs`), it claims the
   next run with room, oldest first, and launches it in a thread. It looks again every 2 s, and at
   once when a launch ends.
3. **Runs at once, per place.** A place may set how many of its runs launch or run at once; the
   claim skips a place that is full. This computer's limit is a Settings entry; a remote place's is
   a field of its own. Unset means no limit, which is today's behaviour.
4. **The claiming worker owns the run.** `pid_host` is written at the claim, so a restarting
   worker ends only its own interrupted launches, and another worker can tell whose they are.
5. **Nothing waits for ever.** `queued` cannot be lost: it is a row. A `launching` run whose
   owner is no longer present, for longer than the lost-after setting, is ended with that reason
   by any worker's heartbeat. `running` keeps its silence rule.
6. **A place with unfinished runs cannot be removed**: the write is refused and names the runs.
7. **Worker presence is served** with the runner list, so Home can say *No worker is running* when
   runs wait and none is there to start them.
8. Home names a waiting run's place in the queue: *2nd in the queue*.
9. Wiener's Postgres tests remove the rows they write.

## Non-goals

- Persisting Redis: nothing durable lives there now.
- `LISTEN/NOTIFY`: 2 s polling on an indexed column is enough for a lab's runs; it can replace
  the sleep later without changing the claim.
- Priorities or fair share between people.

## Approaches considered

- **Keep arq and reconcile** (Airflow, Dagster, Prefect): job id per run, timeouts on every
  waiting state, a sweep comparing the record with arq. Smaller, and keeps two stores to agree.
- **Redis as the truth for waiting runs**: used by none of the tools looked at; Redis here is not
  durable, and the run's folded record is what replays read.
- **The run table as the queue** (chosen): one source of truth, no dual write, and per-place limits
  and queue positions are one query each. The operator chose it for the long run.

## Decisions

- Claiming reuses `projection.mark_launched`, which locks the row, checks `queued` and appends the
  `LAUNCHED` event: the claim and the fold stay one transaction.
- `launch(run_id)` stays for a named run (tests, and nothing else); the loop calls the part after
  the claim. arq's `launch_job` and `requeue_queued` are deleted.
- The refusal is a new per-key hook on `Installation` (`refusals`), beside `reporters`, `checks`,
  `notes` and `offers`: called with the checked value before it is stored.
- On SQLite (the suite's database) `FOR UPDATE SKIP LOCKED` renders nothing; the concurrency is
  proven on Postgres beside `test_seq_race`.

## Left to the builder

Log wording, the claim query's exact shape, and where the loop's task lives on the worker.
