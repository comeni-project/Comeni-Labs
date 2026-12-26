# Bugs and Plumbing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix the audit 4 findings that plans 1 and 2 do not own (X1, X3, X4, X5, X6, X8, X12,
X13, X14, X17, X18, X20, and the unclaimed raw findings P1-2 F6, P3-1 #5 and P3-1 #6). Each
fix starts as a failing test. Each "two rules for one thing" ends with one owner and a guard.

**Architecture:** Extend existing owners rather than add new ones. Files and cloud schemes:
`comeni_core.data.placement` (`FileAt`, `file_at`, `CLOUD_SCHEMES`). Parameter shapes:
`comeni_core.data.params`. A type's file extensions: `TypeDeclaration` and `Vocabulary`. The
inspection child: `comeni_inspect.launch.Launcher`. Run state: Wiener's own events
(`EventKind.LOST`, `EventKind.LAUNCHED`) folded in `wiener-core`. Admission: one `Check` class per
check in `wiener_api.services.admission.CHECKS`. Run-outputs layout: `comeni_core.artifact.
outputs`. A setting's standing: `Standing` served on `SettingView`. CI calls Make targets.

**Tech Stack:** Python 3, Pydantic v2, FastAPI, SQLAlchemy and Alembic (Wiener), pytest; React,
TypeScript, vitest; GitHub Actions; Docker Compose; nginx; Vite.

**Spec:** [bugs and plumbing](../specs/2026-12-22-bugs-and-plumbing-design.md).

## Global Constraints

- **Research before each task** (operator, 2026-12-22): run the `code-health` skill on the task's
  code first. Read `.claude/skills/code-health/references/smells.md`, look up the principle and the
  named refactoring the task applies, and name both in the commit message. Run it again on the
  branch when the plan ends.
- Each fix starts as a failing test, run and seen to fail for the stated reason. A guard gets a
  row in `tests/fixtures/guard-ledger.md` recording how it was broken and that it failed.
- Pure packages (`comeni-core`, `comeni-flow`, `mendel-resolver`, `mendel-compiler`,
  `mendel-authoring`, `wiener-core`, `dag-core`, `comeni-report`) do no I/O. `file_at`,
  `Vocabulary.types_named`, `outputs.*` and the new fold fields are data and pure functions.
  `comeni_inspect.launch` runs a subprocess and is not in a pure package. No new package
  dependency edge is added; `mendel-forge` already depends on `comeni-inspect`.
- **After every task that changes a route or a served model:** `make client` (commit the diff in
  `frontend/src/api` and `frontend/src/wiener/api`), `SERVED_SURFACE_WRITE=1 uv run pytest
  tests/repo/test_served_surface.py`, `uv run python tools/generate_architecture.py`. When an
  operation is added, add it to `packages/mendel-api/tests/infrastructure/test_openapi.py:32` or
  `packages/wiener-api/tests/test_wiener_openapi.py:18`.
- **Test commands.** Pure-package tests and `tests/repo`, `tests/guards` files run by path, after
  checking the directory's `conftest.py` has no database fixture (`grep -l "db_session\|truncate"
  <dir>/conftest.py`). Anything in `mendel-api`, `mendel-agent` or `wiener-api` runs only through
  `make test-db && make test`, after confirming the database URLs. Never run bare `uv run pytest`
  over `packages/`. Frontend: `cd frontend && npx vitest run <file> && npx tsc -b`.
- Tests do not import other test modules; shared helpers go in `tests/support/`.
- New diagnostics are declared in `packages/comeni-core/src/comeni_core/diagnostics.yml` and
  emitted through `coded()`. Pick the number when the task runs (plans 1 and 2 add codes too).
  Regenerate the reference with `uv run python tools/generate_diagnostics_doc.py`.
- **UI tasks** end with a browser check: `make dev`, the named screen at 1440×900 and 390×844.
- **No migration** was planned (one was needed; see the Ledger, Task 9). Task 9 derives its new fold fields from the
  existing `phase` column. (The dev stack runs `alembic upgrade head` on every `wiener-api`
  start, `docker-compose.yml:396`, so any migration would reach the dev database at the next
  `make dev`.)
- Registry data changes land in a writable checkout of the registry repository, not in the
  detached submodule (Task 11).
- GitHub Actions stay pinned by commit SHA (Tasks 15, 16).
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Stay on
  `feat/one-source-of-truth`; do not push.

## Order with plans 1 and 2

| Must land first | Then | Why |
|---|---|---|
| This plan's Task 3 (X13) | Plan 2 Task 3 | Plan 2 Task 3 imports `format.ts` in `RunOn.tsx`, `Runners.tsx` |
| This plan's Task 4 (X3) | Plan 2 Task 11 | Task 11 moves `prove._run`'s callers into `proofs.py` |
| This plan's Task 5 (X5) | Plan 2 Task 4 | This plan owns the cloud schemes; Task 4 adds no `scheme` |
| Plan 2 Task 1 | This plan's Task 9 (X6) | Uses `RunPhase.ended`; both edit `wiener_core/state.py` and `launcher.py:382` |
| This plan's Task 9 | This plan's Task 10 (X14) | Demo replays use the new events |
| Plan 1 Task 12 | This plan's Task 13 | Both edit `wiener_api/services/artifacts.py` near `CONFIG` |
| Plan 2 Task 14 | This plan's Task 15 (CI) | CI then runs every guard through `make test` |

Plan 2 Task 12 owns X11 (the Markdown Download block); nothing is left for this plan. Plan 2
Task 13 and this plan's Task 8 both edit `LivingCanvas.tsx`, in separate hunks. This plan's
Task 7 lands before plan 2 Task 3; plan 2 Task 3 rebases on it (both edit `routes/runners.py`
and `runners/base.py`, in separate hunks).

Suggested sequence: Tasks 1-8, plan 1, plan 2, Tasks 9-17. Tasks 11, 12, 14 and 16 depend on
neither plan.

### Lost runs: what "ended" means

A run is lost when the worker gives up on it; it is not sticky, because a later Nextflow event
brings it back (`worker.py:85-93`'s comment). Plan 2 Task 1 puts `LOST` in `ENDED`, and that
stays: on screen, in filters, in retention and in deletion, a lost run is ended. What changes is
the projection's side effects (`projection.py:37,317-334`), which today fire whenever
`state.phase in _TERMINAL`:

- **Telemetry export and the "ended" publish** happen once, on the event that first puts a
  terminal event in `state.terminal_seen` (`not prior.terminal_seen and state.terminal_seen`).
  Entering `LOST` exports nothing and publishes with `ended=False`; the worker's
  `stream.retire` stays as today. A run lost for good exports no outcome.
- **The in-flight gauge** goes down on entering `LOST` from `RUNNING` and back up on leaving
  `LOST` for `RUNNING`, so a recovered run is counted again. A true terminal event after a
  recovery takes it down once, as today.
- `_TERMINAL` in `projection.py` is deleted; the checks read `terminal_seen` and `RunPhase.LOST`.

#### Change to plan 2

One line in plan 2 Task 1's **Files** list, the item `services/projection.py:37`, becomes:

> `services/projection.py:37` (replace `_TERMINAL` with `ENDED`, a no-op today because the fold
> never yields `LOST`; plan 3 Task 9 then deletes it in favour of `state.terminal_seen`, so add
> no test that pins export on `LOST`)

Nothing else in plan 2 changes. `ENDED == {SUCCEEDED, FAILED, CANCELLED, LOST}` stands.

## Review Focus

1. `make demo-seed` against a running stack makes a draft that opens in the builder; the test
   fails if a seed request body does not match the route's model.
2. A forge proof whose inspection child is killed (exit -9, empty stdout) is not a pass.
3. `file:///data/a.fq` is placed as `/data/a.fq`; `~/a.fq` and `gs://b/a.fq` are refused with a
   coded reason at submit, preview and launch alike.
4. A run the worker gives up on reads `lost` through `projection.restored` and the report; a
   later Nextflow event brings it back to `running`. A replay keeps both. A recovered run
   exports one outcome and the in-flight gauge returns to 0. Two workers cannot launch one run.
5. Demo runs: `run_succeeded`, `last_seq` and task rows equal what the fold produces from their
   events.
6. A `.gff3` annotation is offered as a reference; a per-sample read type other than
   `fastq.reads` is never offered.
7. A step card lists each setting once, in the same group `valuesOf` counts it in.
8. CI's PR job runs `make check`; a new Wiener router prefix not in nginx or Vite fails a test.

---

### Task 1: The demo seed opens its draft through the routes (X1)

**Files:**
- Modify: `tools/seed_demo.py:1-9` (docstring), `:115-134` (delete `graph_of`), `:396-437` (`seed`)
- Modify: `tests/repo/test_seed_demo.py` (drop `graph_of` tests, use the checker)
- Create: `tests/support/api_routes.py` (the route walker, shared with Task 16),
  `tests/support/api_contract.py`
- Modify: `packages/wiener-api/tests/test_ingest.py:8-25` (use the shared walker)

**Interfaces:**
- Consumes: `mendel_agent.main.create_app` (the served Mendel app, `Makefile:231`, so routes the
  agent adds are seen), `wiener_api.main.create_app`; routes `openPipelineFile`
  (`POST /api/pipeline/drafts/import`, `PipelineFileIn{text, name}`, `extra=forbid`,
  `routes/build.py:245-251`), `listDrafts`, `keepDraft`, `readArtifact`
  (`GET /api/pipeline/drafts/{draft_id}/artifact`).
- Produces: in `api_routes.py`, `routes_of(app: FastAPI) -> list[tuple[str, APIRoute]]` (the full
  path with every include prefix, and the route), walking `_IncludedRouter.original_router.routes`
  as `test_ingest._paths` does today. In `api_contract.py`, `RequestChecker(app: FastAPI, base:
  str = "/api")` with `check(method: str, path: str, body: object | None) -> None`: it prepends
  `base` to the seed's relative path, matches by method and the route's compiled path, validates
  `body` with the route's body model, and raises `AssertionError` naming the route and the
  validation error, or "no route" (a missing route always fails). `seed(args) -> dict[str, str |
  None]` whose `action` is `"created"` or `"found"`.

- [ ] **Failing tests.**
  - `test_seed_demo.py::test_every_seed_request_matches_the_api`: a fake `Api` subclass records
    each `(method, path, body)` and returns canned replies; every recorded request passes
    `RequestChecker(create_app()).check(...)`. The canned replies cover `listDrafts` (empty), the
    create call, `keepDraft` and `readArtifact`. Assert the recorded list is nonempty first.
  - `test_seed_demo.py::test_the_checker_sees_routes`: `routes_of(create_app())` holds at least
    one POST route with a body model, and `check("POST", "/pipeline/drafts", {"graph": {}})` raises.
  - `test_seed_demo.py::test_the_starter_is_a_pipeline_file`: `imported.parse(DEFAULT_STARTER.
    read_text())` returns a `Pipeline` (pure; no database).
- [ ] Run `uv run pytest tests/repo/test_seed_demo.py -q`. Expected: the first fails on `POST
  /api/pipeline/drafts` with `extra_forbidden` for `graph`; the other two pass (they pin the
  checker and the starter, and are shown able to fail in the ledger step).
- [ ] Implement `routes_of`, then `RequestChecker`; point `test_ingest.py` at `routes_of`.
- [ ] Implement `seed`: read the starter text; when `existing_draft` finds the name and not
  `--fresh`, use it (`"found"`); else `POST /pipeline/drafts/import` with `{"text": text,
  "name": args.name}` (`"created"`). **`kept` is expected to be `false`** and `differences`
  nonempty: a starter always differs from its build. The seed does not treat that as a failure,
  and calls `keepDraft` as today. Fake runs read step processes from `readArtifact`'s text.
  Delete `graph_of` and the `POST /pipeline` call.
- [ ] Run the test. Expected: pass. Run `make demo-seed` against `make dev` once and open the
  builder URL it prints.
- [ ] Break it once (send `graph` again), see the test fail; break the checker (return on no
  route) and see `test_the_checker_sees_routes` fail; ledger rows for both.
- [ ] Commit: `fix: the demo seed opens its draft as a pipeline file`.

### Task 2: Versions come from the manifests (X8)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/__init__.py:53`,
  `packages/mendel-compiler/src/mendel_compiler/__init__.py:11`,
  `packages/mendel-resolver/src/mendel_resolver/__init__.py:55`,
  `packages/mendel-api/src/mendel_api/main.py:92`, `packages/wiener-api/src/wiener_api/main.py:42`
- Modify: `tests/repo/test_release_workflow.py:19-27` (`_versions`)
- Regenerate: `frontend/openapi.json`, `frontend/openapi.wiener.json` (`make client`)

**Interfaces:** Produces `__version__: str = importlib.metadata.version("<dist>")` in each
package; `FastAPI(version=metadata.version("mendel-api" | "wiener-api"))`. `importlib.metadata`
is allowed in pure packages (`tests/guards/test_purity.py:132`).

- [ ] **Failing test.** `_versions()` also returns `comeni_core.__version__`,
  `mendel_compiler.__version__`, `mendel_resolver.__version__`, and `info.version` of both
  `create_app().openapi()`s and of `frontend/openapi.json` and `openapi.wiener.json`.
  `test_every_manifest_carries_the_one_product_version` then fails.
- [ ] Run `uv run pytest tests/repo/test_release_workflow.py -q`. Expected: `0.1.0` against `0.0.5`.
- [ ] Implement; `make client`.
- [ ] Run it again. Expected: pass. Add one line to `docs/how-to/development/release.md:47`
  saying the code reads the manifests.
- [ ] Commit: `fix: package and API versions read the manifests`.

### Task 3: One byte formatter and one "ago" (X13)

**Files:**
- Create: `frontend/src/format.ts`, `frontend/src/format.test.ts`, `frontend/src/format.guard.test.ts`
- Modify: `frontend/src/analysis/data/values.ts:19-25`, `analysis/data/Files.tsx:15-21`,
  `analysis/run/units.ts:15-21`, `analysis/data/Start.tsx:148` (inline B/KB/MB),
  `analysis/run/Overview.tsx:244` (`const gb = ...`), `registry/states.tsx:66-73`,
  `preferences/Runners.tsx:90-97`, `analysis/run/RunOn.tsx:6`, and every importer of the old names

**Interfaces:** Produces `bytes(n: number): string` and `ago(iso: string, now: number =
Date.now()): string`. `ago` keeps today's argument type (both copies take an ISO string), so no
call site converts.

- [ ] **Failing tests.** `format.test.ts`: `bytes(52428800)` is the chosen wording; `bytes(0)`,
  `bytes(1023)`, `bytes(1536)`; `ago` at 30 s, 3 h and 2 days before a fixed `now`.
  `format.guard.test.ts`: reads `src/**/*.{ts,tsx}` outside `src/api`, `src/wiener/api` and test
  files, and finds outside `format.ts` no `function bytes`, `function size`, `function ago`,
  `const ago`, and no unit literal `" KB"`, `" MB"`, `" GB"`, `"KB"`, `"MB"`, `"GB"`.
- [ ] Run `npx vitest run src/format.test.ts src/format.guard.test.ts`. Expected: module missing;
  the guard lists the five functions and the `Start.tsx` and `Overview.tsx` sites.
- [ ] Implement; pick one wording each (Open 2), delete the copies, update the tests that pinned
  the losing wording.
- [ ] Run vitest on the changed files and `npx tsc -b`. Expected: pass. Browser check: Files,
  Start, the run overview, the run sheet, Settings → Places to run, Registry.
- [ ] Break once (re-add `size` in `Files.tsx`); ledger row.
- [ ] Commit: `fix: one byte and one time-ago formatter`.

### Task 4: One inspection launcher; a crash is never a read (X3)

**Files:**
- Create: `packages/comeni-inspect/src/comeni_inspect/launch.py`,
  `packages/comeni-inspect/tests/test_launch.py`, `tests/guards/test_one_inspect_launcher.py`
- Modify: `packages/mendel-forge/src/mendel_forge/workshop/prove.py:52-67`, and its `_run` calls
  at `:97,116,149,182,204,227,232`
- Modify: `packages/mendel-forge/tests/test_workshop_prove.py`
- Modify: `packages/mendel-api/src/mendel_api/services/inspect.py:53-97`
- Modify: `packages/comeni-inspect/src/comeni_inspect/harness.py:103-111`

**Interfaces:** Produces `@dataclass(frozen=True) class Launcher: command: Sequence[str];
timeout_s: float; environment: Mapping[str, str]; cwd: str = "/"` with
`launch(self, request: wire.Request, payloads: list[bytes]) -> wire.Report`, and
`runner_command(memory_bytes: int) -> list[str]`. `prove` uses `cwd="/"`, as `inspect.py` does,
instead of a fresh temporary folder: the child reads nothing from its working folder.
`prove._run(request, payloads) -> wire.Report`.

- [ ] **Failing tests.** `test_launch.py`, with `command` set to a tiny Python script:
  `test_a_killed_child_is_unreadable` (the script kills itself with signal 9; `report.unreadable`
  names the exit), `test_empty_stdout_is_unreadable`, `test_a_timeout_is_unreadable`,
  `test_a_good_report_is_returned`. `test_workshop_prove.py::
  test_a_crashed_inspection_is_not_a_read`: the launcher command exits 1 with no output, and
  `prove`'s refusal check (`:227`) does not count it as read. `test_one_inspect_launcher.py`:
  the string `"comeni_inspect.run"` occurs in `packages/*/src` only in `launch.py` (and the
  module `comeni_inspect/run.py` itself), and none of `comeni_inspect/harness.py`,
  `mendel_forge/workshop/prove.py` and `mendel_api/services/inspect.py` calls `subprocess.run`
  (by `ast`).
- [ ] Run `uv run pytest packages/comeni-inspect/tests/test_launch.py
  packages/mendel-forge/tests/test_workshop_prove.py tests/guards/test_one_inspect_launcher.py -q`.
  Expected: import error; the prove test counts a crash as a read; the guard lists all three
  sites (`prove.py:59`, `inspect.py:56,77`, `harness.py:110`). If it lists fewer, fix the guard
  before going on.
- [ ] Implement `Launcher` from `inspect.launch`'s body (timeout, `OSError`, exit, parse).
  `mendel_api.services.inspect.launch` keeps `_TURNS` and `_environment` and calls a module-level
  `Launcher`; tests that patch `_command` patch the launcher instead. `prove` builds its own
  `Launcher` with its `KEPT` environment; callers read `report.unreadable` and `report.facts`;
  equality compares `report.to_json()` with the expected file's normalised JSON.
  `harness.run_case(command=…)` uses a `Launcher`.
- [ ] Run the pure tests and `make test-db && make test`. Expected: pass.
- [ ] Break once (drop the exit check), see `test_a_killed_child_is_unreadable` fail; ledger row
  for the guard.
- [ ] Commit: `fix: the forge counts a crashed inspection as unreadable`.

### Task 5: One rule for "is this a file"; the cloud schemes in one place (X5)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/data/placement.py:22-36,138-157`
- Modify: `packages/wiener-api/src/wiener_api/services/launcher.py:224-257,306-326`,
  `routes/runners.py:164`, `packages/mendel-api/src/mendel_api/routes/data.py:342` (through
  `is_cloud`)
- Modify: `packages/comeni-core/src/comeni_core/diagnostics.yml` (one code: a parameter names a
  file Comeni cannot place)
- Create: `packages/comeni-core/tests/test_file_at.py`, `tests/guards/test_one_file_rule.py`

**Interfaces:** Produces in `placement`: `CLOUD_SCHEMES: tuple[str, ...]`; `class Local(NamedTuple):
path: str`; `class Cloud(NamedTuple): uri: str`; `class Unplaceable(NamedTuple): text: str; why:
str`; `FileAt = Local | Cloud | Unplaceable`; `file_at(value: object) -> FileAt | None` (`None`
for a value that is not a file at all: a word, a number, a media type, a plain relative name);
`params_files(params: Mapping[str, object]) -> list[FileAt]`. `is_file(value)` keeps its
signature and becomes `isinstance(file_at(value), Local | Cloud)`, which is how it comes to
accept `file:///…`; `plan` places the normalised `Local.path` or `Cloud.uri`, not the raw text.
The existing `Unplaceable(ValueError)` (two files given one place) is renamed `PlaceClash` first.

- [ ] **Failing tests.** `test_file_at.py` table: `/data/a.fq` → `Local`; `file:///data/a.fq` →
  `Local("/data/a.fq")`; `s3://b/a` and `az://c/a` → `Cloud`; `~/a.fq`, `gs://b/a.fq`,
  `http://x/a`, `../a` → `Unplaceable`; `text/plain`, `3`, `a.fq` → `None`. Also
  `plan({"reads": "file:///data/a.fq"}).files` places `/data/a.fq`.
  `test_one_file_rule.py`, by `ast` over string constants and the literal heads of f-strings in
  `packages/*/src`: (a) a constant starting with `"s3://"`, `"az://"` or `"file://"` occurs only
  in `placement.py` and in the classes that speak that scheme (`wiener_api/runners/s3.py`,
  `runners/azure_blob.py`, `wiener_api/sources.py`), plus `EXCEPTIONS: dict[str, str]`:
  `mendel_compiler/measure_module.py` (pip's `direct_url` `file://`, not a parameter) and
  `mendel_compiler/emit.py` (a comment in emitted text). Docstrings are not constants that the
  scan counts (skip `Expr` string statements). (b) No function named `_looks_like_a_path` or
  `_paths` in `wiener_api`. In `packages/wiener-api/tests`, `test_launcher.py::
  test_unplaceable_values_are_refused` for `~/a.fq` and `gs://b/a.fq`.
- [ ] Run `uv run pytest packages/comeni-core/tests/test_file_at.py tests/guards/test_one_file_rule.py -q`.
  Expected: `file_at` missing; the guard lists `launcher.py:249,256,317` and `routes/data.py:342`.
- [ ] Implement. `paths_outside` walks `params_files`: `Unplaceable` is outside with its `why`;
  `Local` is checked against the roots; `Cloud` against `owned`. `cloud_uris`, `staged_cloud`,
  the preview and `routes/data.py:342` use `is_cloud`. Refusals use the new code.
- [ ] Run the pure tests and `make test-db && make test`. Expected: pass.
- [ ] Break once (add `"gs://"` to the launcher), see the guard fail; ledger row.
- [ ] Commit: `fix: one rule decides which parameter is a file`.

### Task 6: Parameter shapes are typed in comeni-core (X17)

**Files:**
- Create: `packages/comeni-core/src/comeni_core/data/params.py`,
  `packages/comeni-core/tests/test_params.py`, `tests/guards/test_param_shapes.py`
- Modify: `packages/wiener-api/src/wiener_api/routes/runs.py:59-69,354,403`,
  `services/launcher.py:237-238,252-279`, `comeni_core/data/placement.py:148-151`

**Interfaces:** Produces `StagedSample`, `Staged` (moved, same fields and schema names),
`Pattern(pattern: str)`, `shape_of(value: object) -> Staged | Pattern | None`.
`placement.plan`, `params_files`, `staged_cloud` and `cloud_patterns` call `shape_of`.

- [ ] **Failing tests.** `test_params.py`: `shape_of({"stage": [...]})` is `Staged`,
  `shape_of({"pattern": "*.fq"})` is `Pattern`, `shape_of("x")` is `None`, a malformed stage is
  `None`. `test_param_shapes.py`: no `.get("stage")`, `["stage"]`, `.get("pattern")` or
  `{"pattern":` outside `params.py` in `packages/*/src`.
- [ ] Run both. Expected: module missing; the guard lists `launcher.py` and `placement.py`.
- [ ] Implement; the route imports the models; `cloud_patterns` returns `Pattern(...).model_dump()`.
- [ ] Run the pure tests and `make test-db && make test`; `make client` and check the generated
  diff is empty (the schema names must not change). Expected: pass.
- [ ] Break once; ledger row.
- [ ] Commit: `refactor: stage and pattern parameters are typed where placement reads them`.

### Task 7: One admission for submit, preview and launch (X18, P3-1 #5)

**Files:**
- Create: `packages/wiener-api/src/wiener_api/services/admission.py`,
  `packages/wiener-api/tests/test_admission.py`, `tests/guards/test_one_admission.py`
- Modify: `packages/wiener-api/src/wiener_api/routes/runs.py:331-414` (`submit`),
  `routes/runners.py:157-183` (`preview_copies`), `services/launcher.py:420-452`,
  `runners/destination.py:56-103` (`would_copy`); delete `reads_in_place` from
  `runners/base.py:134`, `runners/local.py:51` and `runners/ssh.py:148`

**Interfaces:** Produces `@dataclass(frozen=True) class AdmissionRequest: artifact_id: str;
params: Mapping[str, object]; runner: Runner | None; sources: Sources | None; roots:
Sequence[Path] | None; files: Sequence[DataFile] | None`; `class Refusal(NamedTuple): code: str;
detail: str | dict`; `class Check(ABC)` with `name: ClassVar[str]` and `refusal(self, request:
AdmissionRequest) -> Refusal | None`; classes `HolesFilled`, `NoEmptyValues`, `FilesPlaceable`,
`InsideRoots`, `CloudReadable`, `PatternsFit`, `FilesUnchanged`; `CHECKS: tuple[Check, ...]`;
`admit(request: AdmissionRequest) -> list[Refusal]`. `RunDestination.would_copy(placed: Placed)
-> bool`. A check whose input is `None` passes, so no caller names a check.

- [ ] **Failing tests.** `test_admission.py`:
  `test_submit_preview_and_launch_refuse_the_same_params` (a missing hole, an empty value, a path
  outside the roots, `~/a.fq`, an unreadable cloud object: the three entry points give the same
  code); `test_a_check_with_no_input_passes` (runner `None` skips `CloudReadable`);
  `test_preview_counts_what_staging_copies` (a samplesheet with a renamed file: the preview count
  equals the files `deliver` sends). `test_one_admission.py`, by `ast`: the functions `submit`
  (`routes/runs.py`) and `preview_copies` (`routes/runners.py`) and the launch-time check in
  `launcher.py` call none of `declared_holes`, `paths_outside`, `unreadable`, `cloud_patterns`,
  `changed`; and no class in `wiener_api/runners` defines `reads_in_place`. (The upload view's
  `declared_holes` call at `routes/runs.py:320` is not admission and is not scanned.)
- [ ] Run them through `make test-db && make test`. Expected: preview and submit disagree; the
  guard lists the inline calls and the three `reads_in_place` definitions.
- [ ] Implement. Each check wraps today's code, with today's codes (`MW0102`, `MW0106`,
  `MW0108`, `MW0110`, and submit's). Submit maps refusals to today's 422 bodies; preview adds
  `refusals: list[RefusalView]` to `Copies`; launch raises `Stopped` on the first. The preview
  counts from `placement.plan(params).files` and `would_copy`.
- [ ] Run `make test-db && make test`; `make client`; served surface; OpenAPI tables unchanged.
  Expected: pass. Browser check: the run sheet's copy count.
- [ ] Break once (call `paths_outside` in submit again); ledger row.
- [ ] Commit: `refactor: one admission decides what a run may be given`.

### Task 8: A setting's standing is served (X12)

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/services/build.py:223-260` (`SettingView`),
  `StepView` (`build.py:376`, `groups`) and where the step views are built (today about
  `:645-670`; recheck the range when the task runs)
- Modify: `frontend/src/build/living/StepCard.tsx:52-56,118-138`, `build/living/values.ts:15-22`,
  `build/LivingCanvas.tsx:213`, `build/useBuilder.ts:29-37` (delete `open`, `optionalOpen`),
  and their other users: `build/living/valueMarks.ts`, `build/living/PipelineFile.tsx`,
  `analysis/build/ToolForm.tsx`
- Create: `packages/mendel-api/tests/pipelines/test_standing.py`,
  `frontend/src/build/living/StepCard.standing.test.tsx`

**Interfaces:** Produces `class Standing(StrEnum)` with `OPEN`, `OPTIONAL`, `MEASURED`, `READ`,
`SETTLED` and `heading -> str`; `standing_of(setting: Setting, asked: set[str], step_id: str) ->
Standing`; `SettingView.standing: Standing`; `SettingGroup(standing: Standing, heading: str,
names: list[str])`; `StepView.groups: list[SettingGroup]` in `Standing` order, empty groups left
out.

- [ ] **Failing tests.** `test_standing.py`: an `OMITTABLE` setting left unset is `OPTIONAL` and
  in exactly one group; tier 3 with `read_by_ai` evidence is `READ`; a tier-3 rule over a value
  the person typed is `SETTLED`; every `Standing` has a heading. `StepCard.standing.test.tsx`: a
  step with one optional unset value renders it once, and `valuesOf` on the same step counts it
  under `optional` only.
- [ ] Run them. Expected: no `standing`; the card lists the value twice.
- [ ] Implement. `valuesOf`, `valueMarks.ts`, `PipelineFile.tsx` and `ToolForm.tsx` read
  `setting.standing`; the card maps `groups`; `open` and `optionalOpen` are deleted, so no
  client-side standing rule is left.
- [ ] Run `make test-db && make test`, vitest, `npx tsc -b`; `make client`; served surface.
  Expected: pass. Browser check: a step card with an optional unset value, the pipeline file
  view and the tool form, both viewports.
- [ ] Commit: `fix: a step card lists each value once, as the totals count it`.

### Task 9: Lost and launching are events the fold reads (X6)

Runs after plan 2 Task 1. **No migration:** `restore` derives both new fields from the row's
existing `phase` column. See "Lost runs: what 'ended' means" above for the side effects.

**Files:**
- Modify: `packages/wiener-core/src/wiener_core/events.py:21-55` (`LOST`, `LAUNCHED`, `lost`,
  `launched`; both kept out of `FROM_NEXTFLOW`), `state.py:88-168,221-250` (`RunState.lost`,
  `RunState.launching`, `_phase`, `_advanced`, `restore`)
- Modify: `packages/wiener-api/src/wiener_api/worker.py:85-101`,
  `services/launcher.py:370-386` (`_claim`), `services/projection.py:37,93-104,300-340`
  (`_restore`, `append`'s side effects, `give_up`, `mark_launched`)
- Create: `packages/wiener-core/tests/test_lost.py`, `packages/wiener-api/tests/test_lost_runs.py`,
  `tests/guards/test_phase_from_the_fold.py`

**Interfaces:** Produces `EventKind.LOST`, `EventKind.LAUNCHED`; `lost(run_id: str, at_ms: int,
seq: int) -> RunEvent`, `launched(run_id: str, at_ms: int, seq: int) -> RunEvent`;
`RunState.lost: bool = False` (set by `LOST`, cleared by any `FROM_NEXTFLOW` event);
`RunState.launching: bool = False` (set by `LAUNCHED`, cleared by `LOST` and by any
`FROM_NEXTFLOW` event); `restore(..., phase: RunPhase)` sets `lost = phase is LOST` and
`launching = phase is LAUNCHING`. `_phase` order: a terminal event as today, then `LOST` if
`lost`, `RUNNING` if started, `LAUNCHING` if `launching`, else `QUEUED`. `LOST` sets no
`ended_at_ms`. `projection.give_up(session, lab_id, run_id, at_ms) -> RunState`;
`projection.mark_launched(session, lab_id, run_id, at_ms) -> Run | None`, which locks the row
(`repository.run(..., lock=True)`), returns `None` when its phase is not `QUEUED` (the claim
stays a compare-and-set, `launcher.py:378-383`), and appends `launched(...)` in the same
transaction.

- [ ] **Failing tests.**
  - `test_lost.py`: `replay([started, process events, lost])` is `LOST`; adding a later
    `PROCESS_COMPLETED` gives `RUNNING`; `replay([launched])` is `LAUNCHING`;
    `replay([launched, started])` is `RUNNING`; `replay([launched, lost])` is `LOST`; `admit`
    refuses `lost` and `launched` from the network; for each of those sequences,
    `restore(...)` from the folded state's columns and `phase` equals the fold.
  - `test_lost_runs.py::test_a_lost_run_reads_lost_when_restored`: after the sweep,
    `projection.restored(...).phase is RunPhase.LOST`.
  - `test_lost_runs.py::test_a_recovered_run_exports_one_outcome`: append `[started, lost,
    process_completed, completed]` with telemetry configured to a recorder; exactly one export,
    on `completed`; the in-flight gauge reads 0 at the end; one `ended=True` publish.
  - `test_lost_runs.py::test_a_run_is_not_launched_twice`: two `mark_launched` calls on one
    queued run; the second returns `None`.
  - `test_phase_from_the_fold.py`: no assignment to an attribute named `phase` in
    `packages/wiener-api/src` outside `projection.py`.
- [ ] Run the pure test and the guard. Expected: `LOST` missing on `EventKind`; the guard lists
  `worker.py:94` and `launcher.py:382`.
- [ ] Implement. The worker calls `give_up` and keeps `stream.retire`; `_claim` calls
  `mark_launched`. In `append`, delete `_TERMINAL`: export and `ended=True` publish only when
  `not prior.terminal_seen and state.terminal_seen`; `in_flight(-1)` on `RUNNING → LOST` and on
  `RUNNING →` a terminal phase; today's `+1` rule (`state.phase is RUNNING and prior.phase is
  not RUNNING`, `projection.py:309`) already counts `LOST → RUNNING` again. Keep `test_the_projection_restores_the_folded_state_at_every_event`
  passing.
- [ ] Run the pure tests and `make test-db && make test`. Expected: pass.
- [ ] Break once (restore `run.phase = RunPhase.LOST`); ledger row.
- [ ] Commit: `fix: a lost or starting run is recorded as an event`.

### Task 10: Demo runs replay their events through Wiener (X14)

**Files:**
- Create: `packages/wiener-api/src/wiener_api/demo.py`, `packages/wiener-api/tests/test_demo.py`
- Modify: `tools/seed_demo.py:157-394` (`seed_fake_runs`: build events, pipe them; delete SQL)
- Modify: `tests/repo/test_seed_demo.py`

**Interfaces:** Produces `class DemoRun(BaseModel): run_id: str; artifact_id: str; name: str;
submitted_at_ms: int; runner: str = "local"; events: list[RunEvent]`; `class DemoRuns(BaseModel):
runs: list[DemoRun]`; `replay(session: Session, lab_id: str, runs: DemoRuns) -> list[str]`;
`main() -> int` (`python -m wiener_api.demo`, JSON on stdin). In the tool: `demo_runs(draft_id,
artifact_id, steps, running) -> DemoRuns`.

- [ ] **Failing tests.** `test_demo.py::test_a_replayed_demo_run_matches_the_fold`: after
  `replay`, the `run` row's phase, `run_succeeded`, `last_seq`, `started_at_ms` and the
  `run_task` rows equal `wiener_core.state.replay(events)`; replaying twice changes nothing.
  `test_seed_demo.py::test_fake_runs_write_no_sql`: `demo_runs(...)` validates as `DemoRuns`, and
  `tools/seed_demo.py` contains no `INSERT INTO`.
- [ ] Run. Expected: module missing; `INSERT INTO` found.
- [ ] Implement. `replay` inserts each `Run` as submitted if absent, then `projection.append`
  per event in `seq` order. The tool runs `docker compose exec -T wiener-api python -m
  wiener_api.demo` with the JSON on stdin. Task statuses and kinds come from
  `wiener_core.events`. **The demo "running" run** (`--fake-running`) has no head process, so
  the worker's sweep will mark it lost through Task 9's event once `lost_after_ms` (30 min)
  passes without activity. That is the honest outcome and is kept; the tool's help says so.
- [ ] Run `make test-db && make test` and `uv run pytest tests/repo/test_seed_demo.py -q`; run
  `make demo-seed` with fake runs once against `make dev`. Expected: pass; the runs page shows
  four runs with their outcomes.
- [ ] Commit: `fix: demo runs are replayed through Wiener's fold`.

### Task 11: A type declares its file extensions (X4, P1-2 F6)

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/declared/vocabulary.py:94-125,214-230`
  (`TypeDeclaration.extensions`, `TypeDeclaration.stub`, `Vocabulary.extensions`,
  `Vocabulary.stubs`, `study_types`, `is_per_sample`, `types_named`)
- Modify: `packages/mendel-api/src/mendel_api/services/data/references.py:26-56`,
  `services/data/kinds.py:93-97`, `routes/data.py:116-117`
- Modify: `packages/mendel-compiler/src/mendel_compiler/sheet.py:348-357`
  (`stub_samplesheet(pipeline, data, stubs)`), `inputs.py:173,183` and their callers (pass
  `vocabulary.stubs`)
- Registry repository: add `extensions:` to each study-grain type and to `fastq.reads`, and
  `stub: .fastq.gz` to `fastq.reads`; release as **v0.9.3**; bump the submodule here.
- Create: `packages/comeni-core/tests/test_type_extensions.py`,
  `packages/mendel-api/tests/data/test_reference_candidates.py`,
  `tests/registry/test_type_extensions_declared.py`, `tests/guards/test_no_type_id_suffix.py`

**Interfaces:** Produces `TypeDeclaration.extensions: list[str] = []` (each matching
`^\.[a-z0-9]+(\.[a-z0-9]+)*$`); `TypeDeclaration.stub: str | None = None` (the stub file's
suffix, defaulting to the first extension); `Vocabulary.extensions: dict[str, list[str]] = {}`;
`Vocabulary.stubs: dict[str, str] = {}`; `Vocabulary.study_types() -> list[str]`;
`Vocabulary.is_per_sample(type_id: str | None) -> bool`; `Vocabulary.types_named(file_name: str,
codecs: Sequence[str] = ()) -> list[str]`; `stub_samplesheet(pipeline: Pipeline, data: str,
stubs: Mapping[str, str]) -> tuple[str, list[str]]` (`.txt` for a type with no entry). The
saved-pipeline schema does not change (the rejected alternative was an extension on `Channel`).

- [ ] **Failing tests.**
  - `test_type_extensions.py`, with a fixture vocabulary: `types_named("genes.gff3")` is
    `["annotation.gff"]`, `types_named("ref.fa.gz", (".gz",))` is `["genome.fasta"]`,
    `types_named("genome.fa.fai")` is `["genome.fai"]` (longest wins); `stubs["fastq.reads"] ==
    ".fastq.gz"`.
  - `test_reference_candidates.py`: a data row with `genes.gff3` offers it; a file recognised as
    a per-sample type other than `fastq.reads` is not offered.
  - In `packages/mendel-compiler/tests`, `test_stub_sheet.py::test_reads_stub_keeps_fastq_gz`:
    with today's registry, the stub cells for `fastq.reads` still end `.fastq.gz`.
  - `test_no_type_id_suffix.py`, by `ast`: no `.rsplit(".", 1)` whose receiver is a name
    `type_id` or `t`, and no comparison of a value with the constant `"fastq.reads"` or of
    `str(grain)` with `"study"`, in `packages/*/src`. `EXCEPTIONS: dict[str, str]`:
    `comeni_core/artifact/materialise.py:_stem` (a channel name derived from the id, not a file
    match) and, **in commit 1 only**, `vocabulary.py:_guessed` (the fallback until v0.9.3).
- [ ] Run. Expected: the field is missing; `.gff3` is not offered; the guard lists
  `references.py:27,33,39,43`, `kinds.py:94-95`, `routes/data.py:116`, `sheet.py:357`.
- [ ] Implement in comeni-core and the callers. A type with no declared extensions keeps today's
  reader-family lookup as `_guessed` inside `types_named`. Commit 1 (green with the `_guessed`
  exception).
- [ ] Registry: land `extensions:` and `stub:` in the registry repository with
  `tests/registry/test_type_extensions_declared.py` (every study-grain type declares
  extensions), release v0.9.3, bump the submodule; delete `_guessed` and its guard exception.
  If a stub file name changes in the goldens, check the diff is only those names.
- [ ] Run the pure tests, `make test-db && make test`, `make static`. Expected: pass.
- [ ] Break once (restore the `rsplit` in `references.py`); ledger row.
- [ ] Commit 2: `fix: references are matched by the extensions their type declares`.

### Task 12: The agent and data rows ask their typed owners (X17)

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/services/builds.py` (`steps`, `place`, `built`)
- Modify: `packages/mendel-agent/src/mendel_agent/builder.py:94-111` (`node_of`),
  `view.py:32,50-59`, `chat.py:88,108`
- Modify: `packages/mendel-api/src/mendel_api/services/data/types.py:62` (`Scan.running`),
  `services/data/edits.py:73`, `references.py:70`, `scan.py:291`
- Create: `packages/mendel-api/tests/authoring/test_builds_typed.py`,
  `tests/guards/test_no_raw_build.py`

**Interfaces:** Produces `builds.steps(draft_id: str) -> list[Step]` (empty when nothing is
built); `builds.place(draft_id: str, placed: Mapping[str, tuple[float, float]]) -> None` (under
`draft_mutations.lock`); `builds.built(draft_id: str) -> bool`; `Scan.running -> bool`.

- [ ] **Failing tests.** `test_builds_typed.py`: `place` while another session puts a newer
  build keeps both the newer build and the placement; `node_of` finds a step by contract from
  `steps`. `test_no_raw_build.py`, by `ast` over `packages/mendel-agent/src`: no assignment to
  an attribute `build`, no `**x.build` in a dict display, no subscript or `.get` on `x.build`;
  by regex over `packages/*/src`: no `\.get\("state"\)\s*==\s*"scanning"` and no
  `\.get\("nodes"` on a drawing.
- [ ] Run. Expected: `place` missing; the guard lists `builder.py:98`, `view.py:32,59`,
  `chat.py:88,108` and the three scan readers.
- [ ] Implement. `view.py:32` reads the drawing's nodes through the typed `DraftGraph`.
- [ ] Run `make test-db && make test`. Expected: pass.
- [ ] Break once; ledger row.
- [ ] Commit: `refactor: the agent reads and writes the build through its owner`.

### Task 13: Wiener reads an artifact's pipeline once, and its holes from it (X17)

Runs after plan 1 Task 12.

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/services/artifacts.py:79-84,131-141,195-204,227-260`
- Modify: `packages/comeni-core/src/comeni_core/artifact/pipeline.py` (`Pipeline.holes`)
- Modify: `packages/mendel-compiler/src/mendel_compiler/emit.py` (the `= null` lines read
  `pipeline.holes()`)
- Create: `packages/comeni-core/tests/test_holes.py`, `packages/wiener-api/tests/test_artifact_holes.py`

**Interfaces:** Produces `Pipeline.holes() -> list[str]` (sorted); one `artifacts._pipeline(
artifact_id: str) -> Pipeline | None`; `artifacts._config_holes(text: str) -> set[str]` (the
regex, named, used only for an artifact without `pipeline.yml`).

- [ ] **Failing tests.** `test_holes.py`: for `tests/fixtures/pipeline-v11/pipeline.yml`,
  `holes()` equals the `= null` names in the emitted `nextflow.config`.
  `test_artifact_holes.py`: `declared_holes` of a stored artifact equals `pipeline.holes()`;
  `artifacts.py` defines `_pipeline` once (an `ast` count).
- [ ] Run. Expected: `holes` missing; two `_pipeline` definitions.
- [ ] Implement; `input_shape` calls `_pipeline`.
- [ ] Run the pure tests, `make test-db && make test`, and the golden diff (none expected).
- [ ] Commit: `refactor: an artifact's holes come from its pipeline`.

### Task 14: One run-outputs layout (P3-1 #6)

**Files:**
- Create: `packages/comeni-core/src/comeni_core/artifact/outputs.py`,
  `packages/comeni-core/tests/test_outputs.py`, `tests/guards/test_one_outputs_layout.py`
- Modify: `packages/mendel-compiler/src/mendel_compiler/emit.py:585-591,740-751,1287`,
  `measure_module.py:64,87`, `cli/artifact_verbs.py:28`,
  `packages/mendel-resolver/src/mendel_resolver/measure_steps.py:24,60`,
  `mendel_resolver/resolve.py:939` (`"comeni/measure/pending@0.0.0"`),
  `packages/comeni-report/src/comeni_report/facts.py:29` (`MEASURER_PREFIX` becomes an import),
  `packages/wiener-api/src/wiener_api/services/measured.py:23,40-45,95-128`
- Modify: the guard lookup model where `step.guard.lookup.rule` is declared (`role` field)

**Interfaces:** Produces `MEASURE_PREFIX: str`; `decided_path(step: str, setting: str) -> str`;
`tool_path(role: str) -> str`; `measured_path(sample: str) -> str`; `MEASURED_SUFFIX: str`;
`measure_module_path(name: str) -> str`; `class DecidedLine(NamedTuple): fact: str; value: str;
source: str` with `format() -> str` and `@classmethod parse(text: str) -> DecidedLine | None`;
the lookup's `role: str`.

The browser's `.measured.json` test (`frontend/src/analysis/run/Outputs.tsx:32`) belongs to
plan 2 Task 5 (Wiener classifies output files). When both have landed, Wiener's classifier reads
`outputs.MEASURED_SUFFIX`; if plan 2 Task 5 lands first, this task makes that one-line change.

- [ ] **Failing tests.** `test_outputs.py`: `DecidedLine.parse(line.format()) == line` for
  values holding `:` and `=`; paths for a sample with a dot. `test_one_outputs_layout.py`: no
  string constant containing `"decided/"`, `"comeni/measure/"` or `".measured.json"`, and no
  `rule.split(":")`, outside `outputs.py` in `packages/*/src`.
- [ ] Run. Expected: module missing; the guard lists the sites above, `facts.py:29`,
  `resolve.py:939` and `measure_steps.py:60` included.
- [ ] Implement; `packages/wiener-api/tests/test_measured_ingest.py` builds its fixture with
  `outputs` too.
- [ ] Run the pure tests, `make test-db && make test`, the golden diff (none), and `make verify`
  (emission changed).
- [ ] Break once; ledger row.
- [ ] Commit: `refactor: the files a run publishes have one layout`.

### Task 15: CI calls Make, builds everything and pins Nextflow once (X20)

Runs after plan 2 Task 14.

**Files:**
- Modify: `.github/workflows/ci.yml:67-115` (one `make check` step), `:127-131`
  (`uv build --all-packages --out-dir dist`), `:103-104` (add `with: version:`; the SHA pin stays)
- Modify: `.github/workflows/nightly.yml:21` (comment), `:61-62` (add `with: version:`)
- Modify: `packages/comeni-core/src/comeni_core/spell/directives.py:8` (`NEXTFLOW_RUN`),
  `packages/mendel-compiler/src/mendel_compiler/docker_run.py:20-21` (`IMAGE` built from it)
- Create: `tests/repo/test_ci_calls_make.py`, `tests/repo/test_nextflow_pins.py`

**Interfaces:** Produces `NEXTFLOW_RUN: Final = "26.10.2"` beside `NEXTFLOW_VERSION` (the floor,
unchanged); `docker_run.IMAGE = f"nextflow/nextflow:{NEXTFLOW_RUN}@sha256:…"` (the digest stays
written in `docker_run.py`).

- [ ] **Failing tests.** `test_ci_calls_make.py`: the PR check job's `run:` steps include
  `make check` and no `uv run pytest`, `ruff check` or `tools/*.py` call that `check:` already
  makes; its sync keeps `--group docs`; its env keeps `COMENI_REQUIRE_DB` and
  `COMENI_REQUIRE_AZURITE`; the build step uses `--all-packages`. `test_nextflow_pins.py`:
  `Dockerfile`'s `NXF_VER` and each `nf-core/setup-nextflow` step's `with.version` equal
  `NEXTFLOW_RUN`, and `docker_run.IMAGE` contains it.
- [ ] Run `uv run pytest tests/repo/test_ci_calls_make.py tests/repo/test_nextflow_pins.py -q`.
  Expected: fails on the hand steps, the hand list and the missing `version:`.
- [ ] Implement. The service container is on `127.0.0.1:5442`, which is the `:=` default of
  `TEST_MENDEL_URL`/`TEST_WIENER_URL` (`Makefile:49-50`), so no override is passed (one would
  have to go on the command line, since the environment does not beat `:=`). The check job sets
  up no Node: `make check`'s `architecture` prints SKIPPED without `npx` (`Makefile:148-150`),
  and the separate `architecture` job (`ci.yml:139-156`) stays and runs it with Node. Keep the
  Nextflow static step.
- [ ] Run the tests. Expected: pass. The operator sees the CI run when the branch is pushed.
- [ ] Ledger rows for both tests.
- [ ] Commit: `ci: the pull-request job runs make check and builds every package`.

### Task 16: Compose, path prefixes and small duplicates (X20)

**Files:**
- Modify: `docker-compose.yml:306-385` (`x-wiener-environment`), `ops/compose/prod.yml:20,33,44`
  (`x-mendel-prod-environment`)
- Modify: `Makefile:33` (drop the `COMENI_MEMORY` filter), `:48` (`POSTGRES_TEST_IMAGE`), `:327`
  (`AI_MODEL ?= $(COMENI_AI_MODEL)`); `tests/repo/test_postgres_migration.py:92,195`
- Create: `tests/repo/test_wiener_prefixes.py`; extend `tests/repo/test_compose.py`

**Interfaces:** Consumes `tests/support/api_routes.routes_of` (Task 1). Produces the Make
variable `POSTGRES_TEST_IMAGE`, read by the tests from the Makefile text (no new tool).
`docker-compose.yml:82` and `ci.yml:33` keep their copies, checked equal by the same test (CI's
copy is pinned by digest; the test compares the tag).

- [ ] **Failing tests.** `test_wiener_prefixes.py`: every route prefix of
  `wiener_api.main.create_app()` (its first two path segments, through `routes_of`) is routed to
  Wiener in `ops/nginx/default.conf.template` and `frontend/vite.config.ts`, except
  `EXCEPTIONS = {"/api/health": "Wiener's own health is reached inside the network; /api/health
  through the proxy is Mendel's"}`. It also asserts the set of prefixes found is nonempty and
  includes `/api/runs`. `test_compose.py::test_every_mendel_service_requires_signatures_in_prod`
  (YAML merge of the base and prod files) and `test_wiener_services_share_one_environment`.
  `test_postgres_migration.py` reads the image from the Makefile.
- [ ] Run them. Expected: the anchor test fails. The prefixes test passes today with the
  `/api/health` exception (without it, it fails on `/api/health`, as the review found): show it
  can fail by adding a fake `/api/labs` router, then remove it.
- [ ] Implement the anchors and Make changes; `command_env`'s refusal is the one a person sees for
  a bad `COMENI_MEMORY`.
- [ ] Run the tests and `make dev` once (the stack starts).
- [ ] Ledger rows for the prefixes and signatures tests.
- [ ] Commit: `chore: Wiener settings and routes are written once`.

### Task 17: Close

- [ ] `make check`, `make guards`, `make verify` (Tasks 11 and 14 change emission).
- [ ] Every guard added here has a ledger row.
- [ ] Mark X1, X3, X4, X5, X6, X8, X12, X13, X14, X17, X18 and X20 fixed in
  `docs/notes/audits.md`, with the commit for each; add a `CHANGELOG.md` line per package touched.
- [ ] Archive the spec and plan beside themselves when done.

## Ledger

Run 2026-12-22, in the order 1-8, 11, 12, 14, 16, 13, 15, 9, 10 (13, 15, 9 and 10 ahead of plans 1
and 2: their work needs neither, and the order only kept edits from colliding).

- Ruling, Task 1: `make demo-seed` against `make dev` not run; `make dev` migrates the
  operator's own database. The seed's requests are checked against the served routes instead.
- Ruling, Tasks 3, 7, 8: no browser walk yet (same reason); the browser tests pass. Owed before
  release: Files, Start, run overview and sheet, Settings → Places to run, a step card with an
  optional value, the pipeline file and the tool form, at 1440×900 and 390×844.
- Ruling, Task 2: the pure packages `import importlib.metadata`; the purity guard's closed lists
  now accept that exact dotted module (`68c7d06f`).
- Ruling, Task 3: one wording each: sizes `50 MB` (one decimal under ten), times `12 minutes ago`.
- Ruling, Task 5: `~` and `gs://` were already refused at submit; the live fault was `file://`
  admitted and not placed. A value is refused once, by the rule that owns it.
- Ruling, Task 7: `Runner.reads_in_place` stays; `RunDestination.would_copy` needs a run and a
  work folder a preview has neither of. The preview counts from placement, which was the fault.
- Ruling, Task 8: `StepView.groups` lists every standing, empty ones too, so a value answered on
  the card can join "Settled by a rule". Headings: Needs you, Optional to answer, Measured, Read
  from your data by the AI, Settled by a rule. Test fixtures that skip the server use
  `frontend/src/testing/served.ts`.
- Deviation, Task 9: a migration was needed after all (`a6d3f8b2c741`): `run_event.kind` has a
  check constraint listing the kinds. It only widens it; no row changes.
- Ruling, Task 11: registry v0.9.3 is prepared on the local branch `types-declare-extensions` of
  the registry checkout, not pushed or released (the operator's to approve). Until it is, the
  `.gff3` test is a strict xfail and the stub's `.fastq.gz` stays a named exception in the guard.
- Ruling, Task 13: the holes stay read from the emitted `nextflow.config`: it is the file that
  runs, so it owns which values are open; a `Pipeline.holes()` would copy the emitter's decision.
- Ruling, Task 14: `make verify` not run: the emitted pipeline is byte-identical to the stored
  example.
- Ruling, Task 15: the check job installs Node 22 and runs the architecture check through
  `make check`, so the separate architecture job is gone.
- Ruling, Task 11 (after review): the stub's `.fastq.gz` stays where the stub is written, a named
  guard exception: `publish` loads no registry by design, so no vocabulary is at hand there.
  `TypeDeclaration.stub` and `Vocabulary.stubs`, which nothing read, were removed (`9a8795b4`).
- Final review (2026-12-22, fresh agent, `.superpowers/audit-4/plan3-code-review.md`): six
  important findings, all fixed: a lost run whose Nextflow exits now ends (`447b2e25`); admission
  builds its own request and owns its rules (`ac2225c0`); the unread stub field (`9a8795b4`); one
  pipeline loader in Wiener (`84aef789`); demo runs last as their tasks did (`d8daf701`); wider
  guards (`9a8795b4`, `ac2225c0`). Minors fixed: the stale rulings here, the changelog's Make
  notes, `Vocabulary.types_ending`, the downgrade's comment. Minors left: `make architecture`
  still skips without Node (CI now has it); the forge's inspection child runs from `/`; the demo
  seed's name check reads the first 200 runs; a lost run's tail is retired though it may return
  (older than this plan).

## Open

1. **Indexes as references.** Whether a person supplies a HISAT2 or STAR index, and whether a
   multi-file index (a prefix, or a folder of `SA`, `Genome`, …) is one candidate. Task 11
   declares extensions either way; offering a folder is a new capability, not planned.
2. **Wording not yet chosen:** byte and "ago" text (Task 3), the unplaceable-file diagnostic
   (Task 5), the `Standing` headings (Task 8). Each is a short choice when the task runs.
3. **An existing draft in the seed (Task 1).** The seed now leaves an existing draft as it is
   instead of "refreshing" it. A refresh would be delete and re-import, which changes the id.
4. **`readArtifact` without `keep`.** Fake runs already need the kept files (`bundle_of`).
   Confirm `--no-keep` with fake runs is refused with a clear message.
5. **A lost run's telemetry.** With the semantics above, a run lost for good exports no
   outcome, so `telemetry.py`'s `no_events` outcome (`:148,168`) is never sent. If the operator
   wants lost runs in the telemetry backend, export on `LOST` and mark it superseded when the run
   recovers; not planned.
6. **The Nextflow floor** (25.10.4 against the 26.10.2 runtime) stays an operator decision.
7. **Not reached:** `sources.configured` and `runners.configured` may be copies (P3-1); plan 2
   Tasks 3 and 4 edit both. `services/telemetry.py` was not read beyond the phase it reports.

## Review rulings

Review: `.superpowers/audit-4/plan3-review.md`. I checked each Critical and Important finding
against the code before acting. All were confirmed and taken: C1-C7, I1-I10 and M1-M8. These are
the choices made where a finding left one open, and the one place I kept my version.

- **C1.** The walker moves to `tests/support/api_routes.py` (`routes_of`), and
  `test_ingest.py` uses it. The checker is built from `mendel_agent.main.create_app` (M5) and
  prepends `/api`.
- **C2.** The import route takes the starter. `kept: false` is expected and is not treated as a
  failure; a pure test pins that the starter parses.
- **C3.** `LOST` stays in `ENDED` (shown as ended). The projection's side effects key on
  `terminal_seen`, not on the phase; the in-flight gauge is reversible. Plan 2 needs one wording
  change to Task 1's Files list ("Change to plan 2", above), and no change to its code or tests.
- **C4.** `mark_launched` is the locked compare-and-set; `_claim` calls it.
- **C5.** `_guessed` is a guard exception in commit 1 only. `materialise._stem` is a permanent
  exception: it derives a channel name, not a file match. The guard uses `ast`, so
  `rules_ai.py:149` (`PROMPT_ID.rsplit`) does not match.
- **C6.** Route (a): `stub_samplesheet` takes `stubs: Mapping[str, str]` from its callers.
  `TypeDeclaration.stub` pins `fastq.reads` to `.fastq.gz` instead of "first extension". The
  saved-pipeline schema is unchanged.
- **C7.** `/api/health` is a named exception, not routed to Wiener: through the proxy it is
  Mendel's health, and moving it would change what the deployment's health check reads.
- **I1.** *Superseded when run: a migration was needed, see the Ledger (Task 9).* No migration. The fold holds `lost` and `launching` booleans, cleared by any Nextflow
  event, and `restore` reads them from `phase`. `launching` is used instead of `launched`, which
  avoids the cancelled-while-queued edge the review names.
- **I4.** **Partly kept my version.** The three Python copies are added to Task 14. The
  browser's `.measured.json` test (`Outputs.tsx:32`) is left to plan 2 Task 5, which already
  modifies `Outputs.tsx:20-40` to read Wiener's classification. A plan 3 frontend guard would
  overlap with that task.
- **I8.** *Superseded when run: the check job installs Node and the architecture job went, see the Ledger (Task 15).* The check job keeps `--group docs` and gets no Node. `make check` skips architecture
  there, and the separate `architecture` job keeps running it. No URL override is needed.
- **I9.** The row is deleted; Task 7 lands first, and plan 2 Task 3 rebases.
- **M3.** `Launcher.cwd` defaults to `"/"`, and the forge uses it too, rather than adding a cwd
  factory.
- **M7.** A demo "running" run becoming lost after 30 minutes is kept, because it is the true
  outcome for a run with no process. The tool's help says so.
- **M8.** `docker_run.IMAGE` is built from `NEXTFLOW_RUN`, and the digest stays beside it.
