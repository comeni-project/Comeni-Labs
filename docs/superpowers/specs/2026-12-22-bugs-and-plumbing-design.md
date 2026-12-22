# Bugs and plumbing: design

Plan 3 of three for [audit 4](../../notes/audits.md) ("4. Abstraction"). Plan 1
([one condition parser](2026-12-21-one-condition-parser-design.md)) owns X2 and most of X16.
Plan 2 ([kinds as classes](2026-12-21-kinds-as-classes-design.md)) owns X7, X9, X10, X11, X15
and X19. This plan owns everything else in X1 to X20, and the audit's raw findings that neither
plan claims. Raw evidence is in `.superpowers/audit-4/P*.md` (not published).

The plan: [bugs and plumbing](../plans/2026-12-22-bugs-and-plumbing.md).

## Intent

Each item is a bug or a second copy of something that already has an owner. Each fix starts
with a test that fails against today's code. Where a whole class of fault is possible (a second
copy creeping back), a guard pins the one owner. No item adds a new abstraction where an existing
one can be extended.

## What is wrong

| Item | Where | What |
|---|---|---|
| X1 | `tools/seed_demo.py:396-410`, `:115-134` | `make demo-seed` POSTs and PUTs `{"graph": …, "name": …}`. Since `c10c2070`, `DraftIn` (`routes/build.py:169`) takes only `name` with `extra="forbid"`, and `DraftSave` (`:179`) is a rename needing `expected_revision`. `graph_of` copies a frontend `graphOf` that no longer exists. `POST /pipeline` (`buildPipeline`, `:87`) still exists. `tests/repo/test_seed_demo.py` mocks the API, so it passed. |
| X3 | `mendel_forge/workshop/prove.py:52-67` | `_run` ignores `returncode` and turns empty stdout into `{}`, which every caller (`:83,97,112,116,149,182,204,227,232`) reads as "read, no facts". A crashed or killed child counts as a read. `mendel_api/services/inspect.py:71-97` (`launch`) treats a non-zero exit as `unreadable`. `comeni_inspect/harness.py:103-111` (`run_case`) is a third launcher that also ignores the exit. The environments differ (`prove.KEPT` against `inspect._environment`). |
| X4 | `mendel_api/services/data/references.py:26-56`, `kinds.py:93-97` | A study type's file extension is guessed as `"." + type_id.rsplit(".", 1)[-1]` unless a format reader lists it. `.gff3`, HISAT2 `.ht2` and a STAR index are never offered. Unassigned reads are skipped only when `recognised == "fastq.reads"` (`:33`). `str(grain) == "study"` is written three times (`references.py:27`, `kinds.py:95`, `routes/data.py:116`). `TypeDeclaration` (`comeni_core/declared/vocabulary.py:94`) declares no extensions. |
| P1-2 F6 (unclaimed) | `mendel_compiler/sheet.py:357` | The stub samplesheet's suffix is `.fastq.gz` only when `type_id == "fastq.reads"`, else `.txt`. Same missing fact as X4. |
| X5 | `wiener_api/services/launcher.py:224-249,306-326`, `routes/runners.py:164` against `comeni_core/data/placement.py:22-35` | Two rules for "is this a file". `file:///data/a.fq` passes `paths_outside` (it checks the path the URL names) but `placement.is_file` says no, so it is neither placed nor uploaded. `gs://b/a.fq` and `~/a.fq` are paths to the launcher and not files to placement. The schemes `("s3://", "az://")` are written again at `launcher.py:249,256,317` beside `placement.CLOUD`. |
| X6 | `wiener_api/worker.py:94`; also `services/launcher.py:382` | `run.phase = RunPhase.LOST` (and `run.phase = "launching"`) are written on the row, not folded. `projection.restored`, the report and telemetry read the fold and say `running` (or `queued`). A replay forgets both. `CANCELLED` (`wiener_core/events.py:34`) already shows the right pattern: Wiener's own event. |
| X8 | `comeni_core/__init__.py:53`, `mendel_compiler/__init__.py:11`, `mendel_resolver/__init__.py:55`, `mendel_api/main.py:92`, `wiener_api/main.py:42` | `0.1.0`, in a 0.0.5 product. It reaches `frontend/openapi.json` and `openapi.wiener.json`. `tests/repo/test_release_workflow.py:19-27` reads manifests only; `bundle.py:107` and `wiener_api/routes/runs.py:777` already use `importlib.metadata`. |
| X12 | `frontend/src/build/living/StepCard.tsx:52-56` against `values.ts:15-22` | The card's `settled` never removes `optionalValues`, so an optional unanswered value shows under "Optional to answer" and "Settled by a rule". The card puts `read_by_ai` under "Measured"; `valuesOf` keeps it apart. Standing is worked out from `tier`/`evidence` in three places (`StepCard.tsx:54`, `values.ts:19-20`, `LivingCanvas.tsx:213`). |
| X13 | `analysis/data/values.ts:19-25`, `analysis/data/Files.tsx:15-21`, `analysis/run/units.ts:15-21`; `registry/states.tsx:66-73`, `preferences/Runners.tsx:90-97` | Three byte formatters (`50.0 MB` against `50 MB`) and two "ago" formatters (`3 h ago` against `3 hours ago`). |
| X14 | `tools/seed_demo.py:157-394` | `--fake-runs` writes `run`, `run_event` and `run_task` by f-string SQL through `psql`, with phases and task statuses spelled by hand. The fold's columns stay at defaults (`last_seq` -1, `run_succeeded` NULL), so a demo run's events and projection disagree. The docstring says it replays events. |
| X17 | `mendel_agent/builder.py:94-111`, `view.py:59`, `chat.py:88,108`; `mendel_api/services/data/edits.py:73`, `references.py:70`, `scan.py:291`; `wiener_api/routes/runs.py:59-69`, `launcher.py:237,254-257,267`, `placement.py:148-151`; `wiener_api/services/artifacts.py:79-84,131-141,195-204,227-260` | Raw dicts beside a typed owner. The agent reads `draft.build["pipeline"]["steps"]` beside `services.builds.current`, and writes `draft.build["placed"]` without the draft lock (`builds.put` takes it). `chat.py` decides "built" from drawing nodes. Three readers test `(row.scan or {}).get("state") == "scanning"` beside `stored.scan(row)`. `Staged`/`StagedSample` live in a route module; the launcher and placement re-read `{"stage"}` and `{"pattern"}` from dicts. `artifacts.py` defines `_pipeline` twice (the second replaces the first), inlines a third, and finds holes by regex over `nextflow.config`. |
| P3-1 #6 (unclaimed) | `mendel_compiler/emit.py:585-591,740-751`, `measure_module.py:64,87` against `wiener_api/services/measured.py:23,40-45,95-128` | The run-outputs layout (`decided/<step>.<setting>.tsv`, `fact=value:source`, `<sample>.measured.json`, the `comeni/measure/` prefix) is written by the compiler and parsed by Wiener with no shared owner; a role is recovered by `rule.split(":")[1]` in both. |
| X18 | `wiener_api/routes/runs.py:331-414`, `routes/runners.py:157-183`, `services/launcher.py:420-452` | Submit checks holes, roots, placement, cloud patterns, readability and empty values inline. Preview and launch each check a different subset. The preview counts copies from raw strings and `Runner.reads_in_place`, while staging decides inside `RunDestination` (P3-1 #5, unclaimed). |
| X20 | `.github/workflows/ci.yml:73-115,127-131`, `nightly.yml:21,61-62`; `Dockerfile:52`; `spell/directives.py:8`; `mendel_compiler/docker_run.py:20-21`; `docker-compose.yml:306-385`; `ops/compose/prod.yml:20,33,44`; `ops/nginx/default.conf.template:32-77`; `frontend/vite.config.ts:24-29`; `Makefile:33,48,327`; `tools/command_env.py:88-90` | CI spells out `make check` and skips `docs_status --check`, `doc-paths`, `doc-sizes`, the architecture check and `registry-present`. It builds 3 of 15 packages. Nextflow: floor 25.10.4, runtime 26.10.2 in two files, unpinned in CI. Wiener's environment is copied into four services; prod's `MENDEL_REGISTRY_SIGNATURES: require` three times with no test. Wiener's path prefixes are hand-written in nginx and Vite. `COMENI_MEMORY` values, the Postgres test image and the local model name each have two homes. |

## Goals

- Every item above has a failing test first, then a fix, then a passing test.
- Each "two rules" item ends with one owner and a guard that fails when a second copy returns.
- Demo data goes through the owners: drafts through Mendel's routes, runs through Wiener's fold.
- CI calls Make targets and builds every distribution.

## Non-goals

- Plan 1's and plan 2's items. X11 is plan 2 Task 12; nothing is left over for this plan (checked:
  `format=md` wording is the Download block Task 12 owns).
- Changing the Nextflow floor (25.10.4): an operator decision. This plan only makes every pin read
  one place and the floor sit beside it.
- Offering multi-file indexes (HISAT2, STAR) as one reference: see Open.
- Moving Wiener routes under `/api/wiener`.

## Design per item

**X1. Seed through the draft routes.** `seed()` opens the starter as a pipeline file
(`POST /pipeline/drafts/import`, `PipelineFileIn{text, name}`), so the engine builds it.
`graph_of` is deleted. An existing draft of that name is reused as is (action `"found"`);
`--fresh` imports a new one. Fake runs take step processes from the draft's own artifact
(`readArtifact`), not from a second `POST /pipeline`. The test drives `seed()` against a fake
transport that validates every request against the real app (`mendel_agent.main.create_app`,
the app that is served): `tests/support/api_contract.py`, `RequestChecker(app).check(method,
path, body)`. It walks the included routers (`app.routes` holds `_IncludedRouter`s with no path,
so a naive walk finds nothing and passes), prepends `/api`, treats a missing route as a failure,
and validates the body with the route's own body model. It fails today on `extra="forbid"`. A
starter always differs from its build, so the import answers `kept: false` with differences;
that is expected, and the seed keeps the draft as today.

**X3. One launcher.** `comeni_inspect/launch.py` holds `Launcher` (a frozen dataclass:
`command`, `timeout_s`, `environment`, `cwd="/"`) with
`launch(request, payloads) -> wire.Report`. Every failure is a `Report` with `unreadable`: a
timeout, an `OSError`, a non-zero exit, empty or unparsable stdout. `mendel_api.services.inspect`
keeps its `_TURNS` semaphore and its environment and calls a `Launcher`. `prove._run` returns
`Report` and compares reports, not dicts. `harness.run_case(command=…)` uses it too.

**X4 and P1-2 F6. A type owns its file extensions.** `TypeDeclaration.extensions:
list[str]` (lower case, leading dot, compound allowed: `.fa.fai`), folded into
`Vocabulary.extensions: dict[str, list[str]]`. `Vocabulary` gains `study_types() -> list[str]`,
`is_per_sample(type_id) -> bool` and `types_named(file_name) -> list[str]` (longest matching
extension wins; a compression suffix from `inspection.codecs` is stripped first). `references.
candidates`, `kinds._tables_for` and `routes/data.py:116` ask it. The skip at `:33` becomes
`vocabulary.is_per_sample(found.recognised)`. A type may also declare `stub:` (the stub file's
suffix, default its first extension); `fastq.reads` declares `.fastq.gz`, so stub data does not
change. `stub_samplesheet` sees only the `Pipeline`, so its callers pass `vocabulary.stubs`
(`.txt` when a type has none); the saved-pipeline schema does not change. The registry declares the extensions in its own repository; the
submodule is bumped after the registry release (v0.9.3). Until it is bumped, a type with no declared
extensions falls back to today's reader-family lookup, so nothing regresses; the fallback is
deleted when every study type declares extensions (a registry test checks this).

**X5. One file rule in placement.** `comeni_core/data/placement.py` owns:
`CLOUD_SCHEMES: tuple[str, ...] = ("s3://", "az://")`, `is_cloud(at)`, and
`file_at(value: object) -> FileAt | None`, where `FileAt` is `Local(path)` or `Cloud(uri)` or
`Unplaceable(text, why)`. `file:///x` is `Local("/x")`. `~…`, `gs://…`, any other `scheme://`, and
a relative path that climbs are `Unplaceable`. `is_file(value)` is `isinstance(file_at(value),
Local | Cloud)`; `plan` places `Local` and `Cloud` from the normalised value. The launcher's
`_paths` becomes `params_files(params) -> list[FileAt]` in placement; admission refuses
`Unplaceable` with a new coded diagnostic, and checks `Local` against the roots. `cloud_uris`,
`staged_cloud`, `paths_outside` and `mendel_api/routes/data.py:342` use `is_cloud`. `is_file`
becomes `isinstance(file_at(value), Local | Cloud)`, which is how it accepts `file:///…`.
Guard (by `ast`, over string constants and f-string heads, docstrings skipped): constants
starting `s3://`, `az://` or `file://` appear in `packages/*/src` only in `placement.py`, the
classes that speak that scheme (`runners/s3.py`, `runners/azure_blob.py`,
`wiener_api/sources.py`) and two named exceptions (`measure_module.py`'s pip `direct_url`,
`emit.py`'s comment in emitted text); and nothing in `wiener_api` decides "is a file" except
through placement.

**X17 (parameter shapes).** `Staged`, `StagedSample` and a new `Pattern` move from
`wiener_api/routes/runs.py:59-69` to `comeni_core/data/params.py`, with
`shape_of(value: object) -> Staged | Pattern | None`. `placement.plan`, `params_files`,
`staged_cloud` and `cloud_patterns` take the typed value; the route imports them.

**X18 and P3-1 #5. One admission.** `wiener_api/services/admission.py`: `Check` (ABC:
`name`, `refusal(request: AdmissionRequest) -> Refusal | None`), one class per check
(`HolesFilled`, `NoEmptyValues`, `FilesPlaceable`, `InsideRoots`, `CloudReadable`,
`PatternsFit`, `FilesUnchanged`), `CHECKS` in one tuple, and `admit(request) -> list[Refusal]`.
`AdmissionRequest` carries artifact id, params, runner, sources and roots; a field a caller
cannot know yet is `None`, and a check whose input is `None` passes, so no caller names a check.
Submit returns the refusals as today's 422 bodies; preview returns them beside its counts; launch
raises `Stopped` on the first. The preview counts copies from `placement.plan(params).files`
asked of the runner's destination (`RunDestination.would_copy(placed) -> bool`), and
`Runner.reads_in_place` is deleted.

**X6. Lost and launching are events.** `EventKind.LOST` and `EventKind.LAUNCHED`, Wiener's own
(outside `FROM_NEXTFLOW`), each with one constructor in `events.py`. `RunState` gains two
booleans: `lost` (set by `LOST`, cleared by any Nextflow event) and `launching` (set by
`LAUNCHED`, cleared by `LOST` and by any Nextflow event). `_phase`: a terminal event as today,
then `LOST`, `RUNNING`, `LAUNCHING`, `QUEUED`. So a later Nextflow event un-loses the run, as the
worker's comment wants. **No migration:** `restore` sets `lost = phase is LOST` and `launching =
phase is LAUNCHING` from the existing `phase` column, which keeps the projection equal to the
fold at every event. The worker appends `lost(...)` through `projection.give_up`. The launcher's
claim stays a compare-and-set: `projection.mark_launched` locks the row, returns `None` unless it
is `QUEUED`, and appends `launched(...)` in the same transaction. Guard: no assignment to
`.phase` in `wiener_api` outside `projection.py`.

*What "ended" means for a run that can come back.* `LOST` stays in plan 2's `ENDED`: on screen,
in filters, retention and deletion, a lost run is ended. The projection's side effects stop
keying on the phase (`projection.py:37` `_TERMINAL`, deleted). Telemetry export and the
`ended=True` publish happen once, when the first terminal event enters `terminal_seen`; entering
`LOST` exports nothing. The in-flight gauge goes down on `RUNNING → LOST` and up again on
`LOST → RUNNING` (today's rule already counts any move into `RUNNING`). A run lost for good
exports no outcome. Plan 2 needs only a wording change in Task 1 (in the plan's order section).

**P3-1 #6. One run-outputs layout.** `comeni_core/artifact/outputs.py`: `MEASURE_PREFIX`,
`decided_path(step, setting)`, `tool_path(role)`, `measured_path(sample)`, `MEASURED_SUFFIX`,
`measure_module_path(name)`, `DecidedLine`
(`format() -> str`, `parse(text) -> DecidedLine | None`). The guard lookup carries `role` as a
typed field, so neither side splits a rule id. The copies in `comeni_report/facts.py:29`,
`mendel_resolver/resolve.py:939` and `measure_steps.py:60` import it. The browser's
`.measured.json` test (`Outputs.tsx:32`) goes with plan 2 Task 5, which serves output kinds.

**X8. Versions from metadata.** `__version__ = importlib.metadata.version("<dist>")` in the
three packages; both `FastAPI(version=…)` read their own distribution. The release test's
`_versions()` adds every `__version__` and both OpenAPI `info.version`s.

**X12. A setting's standing is served.** `Standing` (StrEnum: `open`, `optional`, `measured`,
`read`, `settled`) in `mendel_api/services/build.py`, one function `standing_of(setting, asked)`,
and `SettingView.standing`. Plan 2's rule (the browser keeps no kind table) applies, so the step
view also serves the card's groups: `StepView.groups: list[SettingGroup(standing, heading,
names)]` in display order. `StepCard` renders `groups`. `valuesOf`, `valueMarks.ts`,
`PipelineFile.tsx` and `ToolForm.tsx` read `standing`, and `useBuilder`'s `open` and
`optionalOpen` are deleted.

**X13. One formatter module.** `frontend/src/format.ts`: `bytes(n: number): string` and
`ago(iso: string, now?: number): string` (today's argument type). Each caller imports it,
including the inline copies in `Start.tsx:148` and `Overview.tsx:244`; a guard also refuses unit
literals (`" MB"` and the like) outside `format.ts`. Which wording stays is chosen
when the task runs (one line in the Open list).

**X20. CI calls Make.** The PR job runs `make check`; the service container is already at the
Makefile's default test URLs, and the job keeps `--group docs` and its `COMENI_REQUIRE_*`
settings. It sets up no Node, so `make check` skips architecture there, and the separate
`architecture` job keeps running it. The build job runs `uv build --all-packages --out-dir dist`. One
runtime pin, `comeni_core.spell.directives.NEXTFLOW_RUN`, beside the floor `NEXTFLOW_VERSION`; a
repository test asserts that `Dockerfile` `NXF_VER` and the
`setup-nextflow` `version:` inputs in `ci.yml` and `nightly.yml` equal it, and
`docker_run.IMAGE` is built from it. Compose gains
`x-wiener-environment`; prod gains `x-mendel-prod-environment`; a test checks every Mendel
service in the effective prod config requires signatures. A test collects Wiener's path
prefixes from `wiener_api.main.create_app()` (with the same router walker) and asserts nginx and
Vite route each to Wiener, except `/api/health`, which through the proxy is Mendel's.
`COMENI_MEMORY` values live in `command_env.py` only; the Postgres test image is one Make
variable the tests read; `AI_MODEL` defaults to `COMENI_AI_MODEL`. The nightly comment is fixed.

## Alternatives and costs

| Item | Chosen | Alternative | Why not |
|---|---|---|---|
| X1 | Import the starter as a file | Create by name, then drive decisions with the agent's tools | Needs a model or a scripted decision list; the import route already builds from a file. |
| X1 | Reuse an existing draft | Delete and re-import to "refresh" | Changes the draft id, which breaks links people kept; `--fresh` already gives a new one. |
| X1 test | Validate against the app's body models | Validate against `frontend/openapi.json` | The JSON can be stale; the models are the owner. |
| X3 | Launcher in `comeni-inspect` | Forge imports `mendel_api.services.inspect` | Adds a forge-to-API edge; the API is not the owner of the child process. |
| X4 | Declared extensions on the type | Format readers only | Indexes have no reader; it would need a reader per index type to fix an offer list. Cost of chosen: a registry release and a submodule bump. |
| X5 | Normalise `file://`, refuse `~` and other schemes | Refuse `file://` too | `file://` names a local path exactly; refusing it breaks a caller that sends it for no gain. |
| X6 | Events, with `restore` reading the existing `phase` | Fold derives lost from heartbeats and a policy | The policy (`lost_after_ms`) is a setting; putting it into the fold makes replay depend on today's setting. |
| X6 | Two booleans, no migration | `lost_at_ms`/`launched` columns | Columns need an irreversible migration and the dev stack migrates on start; the phase column already holds the answer. |
| X6 ended | `LOST` ended on screen; side effects key on `terminal_seen` | `LOST` not ended | A lost run would sit among running ones, and plan 2's `ENDED` and its guard would change. |
| X4 stub | `stub` on the type, passed to `stub_samplesheet` | An extension on `Channel` | Changes the saved-pipeline schema and its version. |
| X14 | In-process replay command in `wiener-api` | POST events to the ingest app | Ingest refuses Wiener's own kinds and needs the run token per run; a replay command is smaller. |
| X12 | Served `standing` and groups | One TypeScript function | Leaves the server's `open` and the browser's grouping as two rules, and plan 2's guard forbids the browser's heading table. |
| X18 | Check classes in one tuple | One long function | A function cannot say which checks a caller skipped; `None` inputs do, without branching. |
| X20 | `make check` in CI | A test asserting each `check:` prerequisite has a CI step | Keeps two lists. |
| X20 Nextflow | A test asserting the pins agree | Generate the Dockerfile and workflows | Generation for four lines costs more than the check. |

## Order with plans 1 and 2

| Must land first | Then | Why |
|---|---|---|
| Plan 3 X13 (Task 3) | Plan 2 Task 3 | Plan 2 Task 3 imports the one formatter in `RunOn.tsx`, `Runners.tsx`. |
| Plan 3 X3 (Task 4) | Plan 2 Task 11 | Task 11 moves `prove._run`'s callers into `proofs.py`. |
| Plan 3 X5 (Task 5) | Plan 2 Task 4 | Plan 3 owns the cloud schemes; Task 4 adds no `scheme`. |
| Plan 2 Task 1 | Plan 3 X6 (Task 9) | Uses `RunPhase.ended`; both edit `wiener_core/state.py`. |
| Plan 1 Task 12 | Plan 3 X17 artifacts (Task 13) | Both edit `wiener_api/services/artifacts.py` near `CONFIG`. |
| Plan 3 X18 (Task 7) | Plan 2 Task 3, rebase only | Both edit `routes/runners.py` and `runners/base.py`, separate hunks. |
| Plan 2 Task 14 | Plan 3 CI (Task 15) | CI then runs every guard through `make test`. |

Suggested sequence: plan 3 Tasks 1-8, plan 1, plan 2, plan 3 Tasks 9-17. Tasks 11, 12, 14 and 16 depend on neither plan and may land in either window.

## Open

- Whether a person may supply a HISAT2 or STAR index at all, and if so whether a multi-file index
  (a prefix, or a folder) is one candidate. The extensions are declared either way.
- Which byte and "ago" wording stays (X13).
- The words for the new diagnostics (unplaceable file) and the `SettingGroup` headings (X12).
- `sources.configured` and `runners.configured` look like copies (P3-1, not reached); plan 2
  Tasks 3 and 4 edit both, so it is noted for them, not claimed.
