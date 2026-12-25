# Kinds as Classes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every kind family named in audit 4 has one class or enum member per kind in one
registry, and no caller compares a kind string. The families are run phases, runners, data
sources, output files, change kinds, the agent's tools, model dialects, model providers,
model-call purposes, forge pieces, report blocks and cells, and input rules. The browser reads
labels, words, fields and tone from the API.

**Architecture:** Words-only kinds are enum members that carry their words (`RunPhase`,
`Purpose`). Kinds that behave differently are classes behind an ABC with a registry and one
lookup (`Runner`/`KINDS`, `DataSource`/`SOURCE_KINDS`, `OutputKind`, `ChangeHandler`/`CHANGES`,
`Dialect`/`DIALECTS`, `Provider`/`PROVIDERS`, `PieceKind` with the workshop's `PROOFS` and
`CLI_SHAPES`, `Block.markdown`/`Cell.markdown`, `RuleShape`/`RULE_SHAPES`). Two read-only
endpoints serve vocabularies: `readWienerKinds` (`GET /api/wiener/kinds`) and `readKinds`
(`GET /api/kinds`, providers). Per-instance answers go on views that already exist. The browser
keeps one table: tone to colour.

**Tech Stack:** Python 3, Pydantic v2, FastAPI, Jinja2, pytest; React, TypeScript, TanStack Query,
vitest; generated OpenAPI clients (`make client`).

**Spec:** [kinds as classes](../specs/2026-12-21-kinds-as-classes-design.md).

## Global Constraints

- **Research before each task** (operator, 2026-12-22): run the `code-health` skill on the task's
  code first. Read `.claude/skills/code-health/references/smells.md`, look up the principle and the
  named refactoring the task applies, and name both in the commit message. Run it again on the
  branch when the plan ends.
- Each fix starts as a failing test, run and seen to fail for the stated reason. A guard gets a
  row in `tests/fixtures/guard-ledger.md` recording how it was broken and that it failed.
- Pure packages (`comeni-core`, `comeni-flow`, `mendel-resolver`, `mendel-compiler`,
  `mendel-authoring`, `wiener-core`, `dag-core`, `comeni-report`) do no I/O. `Provider`,
  `RuleShape` and `kinds_carrying` in `comeni-core`, and `Tone`/`RunPhase` in `wiener-core`, are
  data and pure functions. No new package dependency edge is added.
- **After every task that changes a route or a served model:** `make client` (commit the diff in
  `frontend/src/api` and `frontend/src/wiener/api`), `SERVED_SURFACE_WRITE=1 uv run pytest
  tests/repo/test_served_surface.py`, `uv run python tools/generate_architecture.py`. When an
  operation is added, add it to the table in `packages/mendel-api/tests/infrastructure/
  test_openapi.py:32` or `packages/wiener-api/tests/test_wiener_openapi.py:18`.
- **Test commands.** Pure-package tests run by path (`uv run pytest packages/wiener-core/tests
  packages/comeni-core/tests packages/comeni-report/tests packages/comeni-ai/tests
  packages/mendel-forge/tests -q`), after checking each has no database fixture with
  `grep -l "db_session\|truncate" <dir>/conftest.py`. Named files under `tests/guards` also run by
  path. Anything in `mendel-api`, `mendel-agent` or `wiener-api` runs only through
  `make test-db && make test`, after confirming the database URLs. Never run bare
  `uv run pytest` over `packages/`. Frontend: `cd frontend && npx vitest run <file> && npx tsc -b`.
- **The new guards run in `make test`.** `make guards` runs four named files only
  (`Makefile:88-90`) and does not exercise them.
- Tests do not import other test modules; shared helpers go in `tests/support/` or the package's
  `*_tests.py` module.
- New diagnostics are declared in `packages/comeni-core/src/comeni_core/diagnostics.yml` and
  emitted through `coded()`. Pick the number when the task runs, not in advance (plan 1 adds codes
  too). Regenerate the reference with `uv run python tools/generate_diagnostics_doc.py`.
- **UI tasks** end with a browser check: `make dev`, the named screen at 1440×900 and 390×844,
  compared with the artboard where one exists. DOM tests do not establish layout.
- Words on screen follow the user's vocabulary: "Starting", not "launching"; "place to run".
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Stay on
  `feat/one-source-of-truth`; do not push.

## Order with plans 1 and 3

| Must land first | Then | Why |
|---|---|---|
| Plan 1 | Task 13 | Both edit `comeni_core/declared/constraints.py` (plan 1 at `:290-296`) |
| Task 1 | Plan 3's lost-run recording (X6) | Plan 3 uses `ENDED` and touches `state.py` |
| Plan 3's formatters (X13) | Task 3 | Task 3 edits `RunOn.tsx` and `Runners.tsx` beside `bytes` and `ago`; it imports the one formatter |
| Plan 3's forge crash (X3) | Task 11 | Plan 3 replaces `prove._run`; Task 11 moves its callers into `proofs.py` and rebases |
| — | Plan 3's file rule (X5) | Owns the cloud schemes; Task 4 adds no `scheme` |
| Task 12 | — | Owns the Markdown Download block; plan 3's Markdown item drops it |
| Task 14's guards | Plan 3's CI (X20) | CI should run `tests/guards/*` (via `make test`) |

Other overlaps are separate hunks (run-start admission and Tasks 1 and 5 in `routes/runs.py`;
raw-dict readers and Task 7 in `read.py`, `data.py`; the step card and Task 13 in
`LivingCanvas.tsx`). Run `make client` per task and rebase the generated files.

## Review Focus

1. A run while it starts: the pill says "Starting"; Jump and the run page give a queued run the
   same colour.
2. A reply where the agent only read: the summary says what it read, never "made a change". An
   old stored conversation still loads.
3. A new member added to `RunPhase`, `ChangeKind`, `Purpose`, `Block`, `Cell`, `KindName`,
   `GroupKind` or a provider with no words or class: a test fails, not the screen.
4. The browser compares no `.phase`, `.kind`, `.provider` or `.purpose` with a literal, and keeps
   no `Record` keyed by served ids, outside generated code (Task 14).
5. `sample1/Aligned.sortedByCoord.out.bam` is an alignment, `multiqc_data/multiqc.log` a log and
   `star_index/SA` an index.
6. A ChatGPT model chosen through the settings API (not the form) is called with temperature 1.
   An LM Studio model (`openai/…` at a local address) is still treated as local.
7. Every change kind's `describe` sentence is the same before and after, on one table. Only
   `observation` changes.
8. Settings → Places to run and Cloud data: the same fields per kind as before, labels from the
   catalogue, kind names from Wiener, SSH called "Cluster over SSH" everywhere.
9. The HTML report is byte-identical before and after Task 12; the Markdown keeps the Download.

---

### Task 1: Run phases own ended-ness, words and tone (X7, Python)

**Files:**
- Modify: `packages/wiener-core/src/wiener_core/state.py` (`Tone`, `RunPhase.ended`, `.words`,
  `.tone`, `ENDED`)
- Modify: `packages/wiener-api/src/wiener_api/routes/runs.py:1226`, `repository.py:319`,
  `services/deletion.py:16`, `services/telemetry.py:148`, `services/retention.py:19-20`,
  `services/projection.py:37` (replace `_TERMINAL` with `ENDED`, a no-op today because the fold
  never yields `LOST`; plan 3 Task 9 then deletes it in favour of `state.terminal_seen`, so add no
  test that pins export on `LOST`), `services/launcher.py:42,382,492,564`, `services/verbs.py:34`
- Modify: `packages/comeni-report/src/comeni_report/sections/run.py:14-19` (`_OUTCOME` keyed by
  `RunPhase`), `sections/heads_up.py:8-9` (`STOPPED`)
- Create: `packages/wiener-core/tests/test_phases.py`, `packages/comeni-report/tests/test_phase_words.py`,
  `tests/guards/test_one_ended_set.py`

**Interfaces:** Produces `Tone(StrEnum)` with `WAITING`, `HAPPENING`, `DONE`, `WRONG`, `STOPPED`;
`RunPhase.ended -> bool`, `RunPhase.words -> str`, `RunPhase.tone -> Tone`;
`ENDED: frozenset[RunPhase]`.

- [x] **Failing tests.**
  - `test_phases.py::test_every_phase_has_words_and_a_tone`: for each member, `words` is
    nonempty and capitalised, and `tone` is a `Tone`.
  - `test_phases.py::test_the_ended_phases`: `ENDED == {SUCCEEDED, FAILED, CANCELLED, LOST}`, and
    `RunPhase.LAUNCHING.words == "Starting"`.
  - `test_phase_words.py::test_the_report_words_every_ended_phase`: `set(_OUTCOME) == ENDED`.
  - `test_one_ended_set.py::test_the_ended_set_is_written_once`: walks `packages/*/src/**/*.py`
    with `ast` and reports a `Set`, `Tuple`, `List` or `frozenset(...)` literal that holds **three
    or more** of succeeded, failed, cancelled, lost, as strings or `RunPhase` attributes. Three
    catches `retention.py:20`; a pair such as `spans.py:140` or `repository.py:300` is another
    question and is not matched. It declares `EXCEPTIONS: dict[str, str]`:
    - `mendel_forge/runner.py`: mendel-forge does not depend on wiener-core, and the edge would
      pull in dag-core.
    - `mendel_api/services/forge/testing.py`: the same reason, for mendel-api.

    It asserts the scan found hits (run it once before the fix to see nine), and that no hit is
    outside `state.py` and `EXCEPTIONS`.
- [x] Run `uv run pytest packages/wiener-core/tests/test_phases.py tests/guards/test_one_ended_set.py -q`.
  Expected: `AttributeError` on `ended`; the guard lists the copies above.
- [x] Implement:
  - One private `_SAID: dict[RunPhase, tuple[str, Tone]]` in `state.py`. Words: Queued, Starting,
    Running, Done, Went wrong, Cancelled, Lost. Tones: waiting, waiting, happening, done, wrong,
    stopped, wrong.
  - `ENDED = frozenset(p for p in RunPhase if p.ended)`.
  - Replace each copy with `ENDED`. In `repository.py`, `notin_(ENDED)`. `retention.py` uses
    `ENDED - {RunPhase.SUCCEEDED}` for `STOPPED`.
  - The launcher uses `RunPhase.LAUNCHING`.
  - The report's tables are keyed by `RunPhase`.
- [x] Run the pure tests and `make test-db && make test`. Expected: pass.
- [x] Break it once (put `TERMINAL = {"succeeded", "failed", "cancelled", "lost"}` back in
  `verbs.py`), see the guard fail, restore; ledger row.
- [x] Commit: `refactor: a run phase knows whether it has ended, and its words`.

### Task 2: Wiener serves its kinds; the browser reads phases (X7, browser)

**Files:**
- Create: `packages/wiener-api/src/wiener_api/routes/kinds.py`; register it in
  `packages/wiener-api/src/wiener_api/main.py` beside `app.include_router(runs_router)`
- Create: `packages/wiener-api/tests/test_kinds_route.py`
- Modify: `packages/wiener-api/tests/test_wiener_openapi.py` (add `readWienerKinds`)
- Create: `frontend/src/wiener/kinds.ts`, `frontend/src/ui/tones.ts`, `frontend/src/wiener/kinds.test.ts`
- Modify: `frontend/src/main.tsx` (prefetch), `analysis/run/phases.ts`,
  `analysis/run/model.ts:25,37-40,132-137`, `analysis/run/RunPage.tsx:91,168-173`,
  `analysis/run/DeleteRun.tsx:7`, `home/progress.ts:11,43-48`, `home/Bands.tsx:26,55-56`,
  `analysis/run/Send.tsx:257`, `build/living/useDownload.ts:59-60`,
  `registry/RegisteredTests.tsx:12,52,105,120`, `app/Jump.tsx:8,161`

**Interfaces:** Produces:
- Python: `PhaseView{phase: RunPhase, words: str, tone: Tone, ended: bool}`;
  `WienerKinds{phases: list[PhaseView]}` (later tasks add `runners`, `sources`, `outputs`);
  `GET /api/wiener/kinds`, operation `readWienerKinds`.
- TypeScript: `useWienerKinds()`; `phaseOf(kinds: WienerKinds | undefined, phase: RunPhase):
  PhaseView | undefined`; `TONES: Record<Tone, {colour: string; ink: string}>`.

- [x] **Failing tests.**
  - `test_kinds_route.py::test_every_phase_is_served`: the response's `phases` equal
    `list(RunPhase)` in order, with each member's words, tone and ended.
  - `kinds.test.ts`:
    - `phaseOf` on a served fixture gives "Starting" for `launching`.
    - `TONES` is declared `satisfies Record<Tone, …>`, so `tsc` refuses a missing tone.
    - The run page and Jump, given the same phase, render the same colour variable.
    - Before the kinds load, a pill renders no raw id.
- [x] Run them. Expected: 404 and a missing module.
- [x] Implement:
  - The route: `def read_kinds() -> WienerKinds`, looping over `RunPhase`. Run `make client`.
  - Prefetch `readWienerKinds` in `main.tsx`.
  - `phases.ts` keeps only `phaseOf` and reads `TONES`.
  - Delete `PHASES`, `colourOf`, `inkOf`, `TERMINAL`, `phaseWords`, `dotOf`, `FINISHED`, `LIVE`
    and the `Send.tsx` words. Callers read `phaseOf(...).words`, `.ended` and `TONES[tone]`.
  - `Bands.tsx:26`'s waiting and starting words come from `words`.
  - `progress.ts:44` returns a progress state of its own (not a phase); it keeps it and reads
    `ended`.
  - `RegisteredTests.tsx` reads `.ended` and keeps its outcome words (it reports tests).
  - `build/useGate.ts:15` is a gate's states, not phases; leave it.
- [x] Run the route test with `make test`, then `cd frontend && npx vitest run && npx tsc -b`.
  Expected: pass. Regenerate the served surface and the architecture map.
- [x] Browser check: a queued, a starting, a cancelled and a failed run on the run page, on the
  home bands and in Jump (⌘K), at both viewports.
- [x] Commit: `feat: the browser reads run phases from Wiener`.

### Task 3: Runner kinds on the class, served (X15 runners)

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/runners/base.py` (`remote`, `kind_label`, `says`,
  `destination_uri`, `detail`); `local.py`, `aws.py`, `azure.py`, `ssh.py` (`SCHEDULER_LABEL`,
  `detail`), `batch.py`; `runners/__init__.py` (`Kind.fields`, `local` in `KINDS`, `runner_class`,
  `configured`)
- Modify: `packages/wiener-api/src/wiener_api/routes/runners.py`:
  - delete `_destination`
  - `RunnerView.kind_label`, `.detail`
  - `RunnersPage.default`
- Modify: `routes/kinds.py` (`runners`)
- Modify: `services/launcher.py:365,510,597-606` and `services/retention.py:43`: call `clean()`
  always, and build the runners once per sweep.
- Modify: `packages/comeni-core/src/comeni_core/settings/catalogue.py`:
  - `:446-448`: `runner.kind` becomes `Setting.text`
  - the `runner.*` help: drop the "AWS:"/"SSH:" prefixes
  - `:491-495`: one scheduler wording
- Modify: `frontend/src/preferences/Runners.tsx:28-56,83`, `analysis/run/RunOn.tsx:12,16,35,52,111-135`,
  `analysis/run/RunPage.tsx:44-51`, `analysis/run/runners.ts:26-29,38`, `analysis/run/useSend.ts:24`,
  `registry/RegisteredTests.tsx:50`, `preferences/Runners.test.tsx:62-65`
- Create: `packages/wiener-api/tests/test_runner_kinds.py`, `tests/guards/test_runner_kinds.py`

**Interfaces:**
- Produces on `Runner`: `remote: ClassVar[bool]`, `kind_label: ClassVar[str]`,
  `says: ClassVar[str]`, `destination_uri(self) -> str`, `detail(self) -> str`.
- Produces on `Kind`: `fields: tuple[str, ...]` (names, display order).
- Produces views: `RunnerKindView{kind, label, says, remote, fields: list[str]}`;
  `WienerKinds.runners`; `RunnerView.kind_label: str`, `RunnerView.detail: str`;
  `RunnersPage.default: str`.
- Consumes `WienerKinds` (Task 2) and plan 3's one formatter module.

- [x] **Failing tests.** In `test_runner_kinds.py`:
  - `test_every_kind_names_its_config_fields`: for each `KINDS` entry with a config,
    `set(kind.fields)` equals `config.model_fields` minus `name`, `label`, `kind`, and each
    name has a `runner.<name>` catalogue field.
  - `test_a_runner_answers_where_it_copies_to`:
    - `AwsBatchRunner(...).destination_uri()` is the store URI.
    - `SshRunner(...)` gives `host:root`.
    - `LocalRunner().destination_uri() == ""`.
    - `remote` is False only for local.
  - `test_ssh_detail_is_its_scheduler`: no `" · "` in it, and `SCHEDULER_LABEL` equals the
    catalogue's `runner.scheduler` option labels.
  - `test_an_unknown_kind_is_unusable`: a record with `kind: "nomad"` is listed under
    `unusable`, not raised.

  Guard `tests/guards/test_runner_kinds.py::test_no_caller_compares_a_runner_kind`:
  - An `ast` scan of `packages/wiener-api/src` for `Compare` nodes on `.kind` against
    `"local"`, `"ssh"`, `"awsbatch"`, `"azurebatch"`, on `.runner` against `"local"`, and for
    `isinstance(…, BatchRunner | SshRunner)`, outside `runners/`.
  - A regex scan of `frontend/src` (not `api/`, `wiener/api/`, `*.test.*`) for
    `.kind ===`/`!==` a runner id, and for `"local"` compared with a runner name.
- [x] Run via `make test` and `uv run pytest tests/guards/test_runner_kinds.py -q`. Expected:
  - the tests fail on the missing attributes;
  - the guard lists `routes/runners.py:46-57`, `launcher.py`, `retention.py`, `RunOn.tsx`,
    `RunPage.tsx`, `Runners.tsx`, `runners.ts`.
- [x] Implement:
  - `Kind` becomes `Kind(config: type[BaseModel] | None, runner: type[Runner], fields:
    tuple[str, ...] = ())`.
  - `KINDS["local"] = Kind(None, LocalRunner)`. `configured` skips a `None` config when
    building from records and always adds `LocalRunner()`.
  - Labels: "This machine", "AWS Batch", "Azure Batch", "Cluster over SSH". `says` comes from
    today's `Runners.tsx`.
  - The browser:
    - The form lists kinds from `useWienerKinds().runners` and renders each kind's `fields`
      with the catalogue's labels and help.
    - `KIND_LABEL`, `KIND`, the `RunPage.tsx` map and the summary split go.
    - `"local"` defaults read `RunnersPage.default`.
    - RunOn's sentences branch on `runner.remote`.
    - `Runners.test.tsx` checks that the form renders the served fields per kind.
- [x] `make client`; `make test`; frontend tests and `tsc`. Expected: pass. Served surface,
  architecture.
- [x] Browser check: Settings → Places to run (add each kind; the fields match today's), the run
  sheet's place menu, a run page on SSH.
- [x] Break the guard once (restore `remote=runner.kind != "local"`), see it fail, restore; ledger.
- [x] Commit: `refactor: a runner kind's label, fields and destination live on its class`.

### Task 4: Data-source kinds give their own environment (X15 sources)

**Files:**
- Modify: `packages/wiener-api/src/wiener_api/sources.py` (`label`, `says`, abstract
  `environment()`, `SourceKind.fields`), `runners/local.py:59-69`, `aws.py:74-85`,
  `azure.py:96-115`, `runners/base.py` (`reads: ClassVar[frozenset[str]]`), `routes/kinds.py`
- Modify: `catalogue.py:516` (`source.kind` becomes `Setting.text`),
  `frontend/src/preferences/Runners.tsx:61-80`
- Create: `packages/wiener-api/tests/test_source_kinds.py`; extend `tests/guards/test_runner_kinds.py`

**Interfaces:**
- Produces on `DataSource`: `label`, `says`, and `environment(self) -> dict[str, str]`.
- Produces on `Runner`: `reads: ClassVar[frozenset[str]]`.
- Produces `SourceKind.fields: tuple[str, ...]`.
- Produces views: `SourceKindView{kind, label, says, fields: list[str]}`, and
  `WienerKinds.sources`.
- No `scheme`: plan 3 owns the cloud prefixes (X5).

- [x] **Failing tests.**
  - `test_source_kinds.py::test_a_source_gives_its_own_keys`:
    - `S3Source(cfg).environment()` has the three `AWS_*` keys.
    - `AzureSource` gives the two `AZURE_STORAGE_*` keys.
    - `LocalRunner().source_environment([s3, az])` is their union.
  - `test_a_source_kind_without_keys_cannot_be_built`: a subclass without `environment` is
    abstract.
  - The guard gains a check for `s.kind`/`source.kind` compared (`==` or `!=`) with `"s3"` or
    `"azure"` outside `sources.py`.
- [x] Run. Expected: `AttributeError`; the guard lists `local.py`, `aws.py`, `azure.py`.
- [x] Implement:
  - `AwsBatchRunner.reads = frozenset({"s3"})`, Azure `{"azure"}`. Local and SSH read both.
  - `reads_pattern`, `reads_bucket` and `cannot_read` ask `source.kind in self.reads`.
  - The AWS and Azure credential dicts are built once, by `aws_environment(...)` and
    `azure_environment(...)` in `sources.py`, which the batch runners reuse.
- [x] `make client`; `make test`; frontend. Served surface, architecture.
- [x] Browser check: Settings → Cloud data, add each kind.
- [x] Ledger row for the guard addition (break: restore the `elif s.kind == "azure"` branch).
- [x] Commit: `refactor: a data source gives Nextflow its own keys`.

### Task 5: Wiener classifies output files (X19 outputs)

**Files:**
- Create: `packages/wiener-api/src/wiener_api/outputs.py`, `packages/wiener-api/tests/test_outputs.py`
- Modify: `routes/runs.py:1011-1023` (`ResultFile.kind`, docstring), `:1068-1080`;
  `routes/kinds.py` (`outputs`)
- Modify: `frontend/src/analysis/run/Outputs.tsx:20-40,89,91,205`, `Outputs.test.tsx:93-98`

**Interfaces:** Produces:
- `OutputKind`, an ABC with `kind`, `label`, `plural`, `result: ClassVar` and
  `claims(self, path: PurePosixPath) -> bool`.
- The kinds `FactOutput`, `IndexOutput`, `AlignmentOutput`, `ReadsOutput`, `TableOutput`,
  `LogOutput`, and the fallback `OTHER`.
- `OUTPUT_KINDS: tuple[OutputKind, ...]`, in order.
- `kind_of_file(name: str) -> OutputKind`: the first claimant, else `OTHER`.
- `ResultFile.kind: str`, `OutputKindView{kind, label, plural, result}`, `WienerKinds.outputs`.

- [x] **Failing tests.**
  - `test_outputs.py::test_a_file_is_classified_by_its_name`, over this table:

    | File | Kind |
    |---|---|
    | `sample1/Aligned.sortedByCoord.out.bam` | alignment |
    | `sample1/quant.sf` | other |
    | `multiqc_data/multiqc.log` | log |
    | `sample1/counts.tsv` | table |
    | `a.bam.bai` | index |
    | `star_index/SA` | index |
    | `salmon_index/pos.bin` | index |
    | `x.measured.json` | fact |
    | `ReadsPerGene.out.tab` | log |

  - `test_the_first_claimant_wins`: for `x.measured.json`, both `FactOutput` and `LogOutput`
    claim it and the answer is the earlier one in `OUTPUT_KINDS`.
  - `test_every_kind_is_served`.
- [x] Run. Expected: `ModuleNotFoundError`.
- [x] Implement from today's `kindOf` regexes, applied to the base name. `IndexOutput` also
  claims a file whose folder name ends in `index` or `_idx`. In the browser:
  - `isResult` reads `result` for `file.kind`.
  - The badge and style tables stay keyed by kind id, with `bam` renamed `alignment`.
- [x] `make client`; `make test`; frontend. Served surface, architecture.
- [x] Browser check: the Outputs tab of a finished STAR or salmon run (files in per-sample and
  index folders).
- [x] Commit: `fix: outputs in a folder are filed by what they are, not called indexes`.

### Task 6: One class per change kind (X9)

**Files:**
- Create: `packages/mendel-api/src/mendel_api/services/change_kinds.py`
- Modify: `packages/mendel-api/src/mendel_api/services/changes.py`: `check`,
  `retracts_something`, `apply` and `describe` delegate; delete the ladders and the inner
  `family` map.
- Create: `packages/mendel-api/tests/authoring/test_change_kinds.py`, `tests/guards/test_change_kinds.py`

**Interfaces:** Produces:
- `ChangeHandler`, an ABC whose methods are all abstract:
  - `kinds: ClassVar[tuple[ChangeKind, ...]]`
  - `check(self, stack, change) -> None`
  - `retracts(self, draft_id, change) -> bool`
  - `apply(self, draft_id, change, stack, *, said, heard, who: str) -> bool`
  - `describe(self, change) -> str`
- One class per behaviour:
  - `Want`, `Input`, `Measurement`, `Require`, `Parameter`, `Asked`, `Retain`, `Observation`,
    `Units`, `Tables`
  - `Pin`, for `pin` and `producer`
  - `PortChoice`, for `role`, `exclude`, `source`, `optional_input` and `whole`, with
    `family: ClassVar[str]` per subclass
- `CHANGES: Mapping[ChangeKind, ChangeHandler]` and `handler(kind) -> ChangeHandler`.
- `changes.*` keep their signatures.

- [x] **Failing tests.**
  - `test_change_kinds.py::test_every_change_kind_has_one_handler`:
    `set(CHANGES) == set(get_args(ChangeKind))`, and no kind is in two classes.
  - `test_describe_is_unchanged`: a table of one `DecisionChange` per kind and today's
    sentence. Record it by running `changes.describe` with the old code first. `observation`
    gets its new sentence.
  - `test_pin_retraction_matches_type_and_states`: for a pin on a site with states, `retracts`
    agrees with what `apply` would retract.
  - Guard: an `ast` scan of `packages/mendel-api/src` for `.kind` compared with any
    `ChangeKind` value outside `change_kinds.py`. A grep finds none in `mendel-agent` or the
    browser today, so the scan stays in mendel-api.
- [x] Run with `make test` (database fixtures). Expected: `ImportError`.
- [x] Implement:
  - Move each branch into its class unchanged.
  - Build `CHANGES` as `{k: h for h in HANDLERS for k in h.kinds}`, with an import-time
    coverage assertion.
- [x] `make test`. Expected: pass. No route changes, so no `make client`.
- [x] Break the guard (put one `if change.kind == "units"` back in `changes.py`); ledger.
- [x] Commit: `refactor: one class per change kind`.

### Task 7: A tool's words and family live on the tool; one test of what is never logged (X10, P2-2 #7)

**Files:**
- Modify: `packages/comeni-ai/src/comeni_ai/agent/tools.py`:
  - `ToolFamily`, `UNKNOWN`
  - `Tool.done`, `.doing`, `.family` (`kw_only`)
  - `Toolset` refusal; `Toolset.facts`
- Create: `packages/mendel-agent/src/mendel_agent/families.py`
- Modify: every `Tool(` in `packages/mendel-agent/src/mendel_agent/` (`read.py`, `data.py`,
  `change.py`, `build.py`, `ask.py`, `console.py`, `forge*.py`). In `builder.py`:
  - `:48-84`: delete `_LABELS` and `_DOING`; `label` formats the tool's words
  - `:180-207`: `_reaches`, `SAMPLE_KINDS`
- Modify: `forge.py:342,352,387`
- Modify: `packages/mendel-agent/src/mendel_agent/routes/authoring_chat.py:181` (`ToolCallEvent`
  gains `writes`, `family`, filled where events are built)
- Modify: `packages/comeni-core/src/comeni_core/spell/marks.py` (`kinds_carrying`)
- Modify: `frontend/src/chat/summary.ts` and its test
- Create: `packages/comeni-ai/tests/test_tool_words.py`, `packages/comeni-core/tests/test_kinds_carrying.py`,
  `packages/mendel-agent/tests/test_tool_families.py`

**Interfaces:** Produces:
- `ToolFamily(BaseModel, frozen)` with `name`, `one`, `many`; and `UNKNOWN`.
- On `Tool`: `done: str`, `doing: str`, `family: ToolFamily`, all `field(kw_only=True)`.
- `Toolset.facts(self, name: str) -> tuple[ToolFamily, bool]`.
- `ToolCallEvent.writes: bool` and `ToolCallEvent.family: ToolFamily`. `ToolCalled` is unchanged
  and nothing new is stored.
- The families `PIPELINE`, `STEP`, `DATA`, `REGISTRY`, `VALUE`, `TOOL`, `BUILD`, `COMPILE`,
  `CHANGE`, `READ`.
- `kinds_carrying(mark: Mark, *unions: object) -> frozenset[str]`.

- [x] **Failing tests.**
  - `test_tool_words.py::test_a_toolset_refuses_a_tool_without_words`:
    `Toolset([Tool(..., done="", ...)])` raises `ValueError`.
  - `test_tool_words.py::test_an_unknown_name_has_the_unknown_family`.
  - `test_tool_families.py::test_every_builder_and_forge_tool_has_words_and_a_family`: in both
    toolsets, `done` and `doing` are nonempty, a read-only tool's family is never `CHANGE`, and
    the five named tools have words.
  - `test_tool_families.py::test_a_stored_conversation_without_families_loads`: a stored
    `ToolCalled` dict from today's format validates into `ToolCallEvent` with the toolset's
    family.
  - `test_kinds_carrying.py::test_both_agents_find_their_sample_views`: it gives
    `{"data", "facts", "samples"}` over `AgentView`, and includes `"sample"` over the forge's
    view union.
  - `summary.test.ts`: three read-only calls with a served `READ` family summarise as
    "Read 3 things", never "Made 3 changes".
- [x] Run. Expected: `TypeError` on the unknown fields, `ImportError` for `kinds_carrying`; the
  vitest case fails on "Made 3 changes".
- [x] Implement:
  - Move each `_LABELS` and `_DOING` entry onto its tool. Write words for the five tools that
    have none, in the user's words, for example `add_reference`: "Added the reference
    {type_id}" and "Adding the reference {type_id}".
  - The forge's `annotate` formats its tools' words.
  - Both agents' `stored`, and the forge's request choice, ask `kinds_carrying`.
  - `summary.ts` groups by `call.family.name` and formats `one`, or `many.replace("{n}", …)`.
- [x] `make client` (the event view changes); `make test`; frontend. Served surface, architecture.
- [x] Browser check: a build chat turn that reads, then sets a value; the collapsed summary line;
  an older conversation reopened.
- [x] Guard `tests/guards/test_sample_views.py`: no `.get("kind") == "sample"` in
  `packages/*/src`. Ledger row.
- [x] Commit: `fix: the chat says what each tool did, from the tool`.

### Task 8: One dialect per model prefix (X15 dialects, X16 Claude test, X19 temperature)

Plan 2 owns X16's duplicate "is this a Claude model" test; no other plan fixes it.

**Files:**
- Create: `packages/comeni-ai/src/comeni_ai/dialects.py`, `packages/comeni-ai/tests/test_dialects.py`
- Modify: `comeni_ai/client.py:263,500-545,591` (delete `_CLAUDE`), `formats.py:83-100` (delete
  `_BY_PREFIX`), `tool_policy.py:7-30` (delete `LOCAL`; `is_local`), `access.py:48,82` (apply
  `fixed`)
- Modify: `frontend/src/preferences/ModelConnections.tsx:33`, `ModelPicker.tsx:120` (delete the
  temperature rules) and their tests
- Create: `tests/guards/test_dialects.py`

**Interfaces:** Produces:
- `Dialect`, an ABC with `prefixes`, `local`, `marks_cache`, `keeps_all_choices`,
  `reply_format: type[ReplyFormat]`, `fixed: Mapping[str, object]`, `claims(model) -> bool` and
  `cache_key_params(cache_key) -> dict`.
- The dialects `AnthropicDialect`, `OpenAIDialect`, `ChatGptDialect`, `OllamaDialect` and
  `LocalOpenAIDialect`, the fallback `GENERIC`, the registry `DIALECTS`, and
  `dialect_of(model: str) -> Dialect`.
- `tool_policy.is_local(access: ModelAccess) -> bool`: the dialect's `local`, or a `base_url`
  host that is not hosted.

- [x] **Failing tests.**
  - `test_dialects.py::test_exactly_one_dialect_claims_each_prefix`, over a table of model ids:
    `anthropic/x`, `claude-x`, `vertex_ai/claude-x`, `openrouter/anthropic/x`,
    `bedrock/anthropic.claude`, `openai/x`, `openai/anthropic/x`, `chatgpt/x`, `ollama_chat/x`,
    `lm_studio/x`, `vllm/x`. Prefixes do not overlap, so plan 1's rule holds here.
  - `test_claude_is_marked_on_both_paths`: the structured path and `_cacheable` agree for every
    id in the table.
  - `test_lm_studio_at_a_local_address_is_local`: `openai/m` with `base_url`
    `http://host.docker.internal:1234/v1` is local.
  - `test_chatgpt_is_called_at_temperature_one`: a `ModelAccess` for `chatgpt/x`, built with
    temperature 0 from the environment, reads 1.0.
  - `test_formats_come_from_the_dialect`: `reply_format_for` is unchanged for today's four
    prefixes.
  - Guard: no `.startswith("` with a model prefix in `packages/comeni-ai/src` outside
    `dialects.py`.
- [x] Run. Expected: `ModuleNotFoundError`; the guard lists `client.py:263,509,510,591` and
  `formats.py`.
- [x] Implement. Set `ChatGptDialect.fixed` from the note behind `ModelPicker.tsx:32` (issue
  457: a reasoning model refuses temperature 0). Read that issue before choosing the value.
- [x] `uv run pytest packages/comeni-ai/tests tests/guards/test_dialects.py -q`, after confirming
  comeni-ai's tests have no database fixture; frontend.
- [x] Browser check: Settings → Models, choose a ChatGPT model. The saved tuning shows no
  temperature added by the browser, and the call record shows 1.
- [x] Ledger row; commit: `refactor: one dialect per model prefix owns how it is called`.

### Task 9: One class per model provider, served (X15 providers)

**Files:**
- Create: `packages/comeni-core/src/comeni_core/settings/providers.py`,
  `packages/comeni-core/tests/test_providers.py`, `packages/comeni-ai/tests/test_provider_dialects.py`
- Modify:
  - `comeni_core/settings/catalogue.py:94-97`
  - `mendel_api/routes/model_setup.py:15-80`
  - `mendel_api/services/probe.py:48-92`
  - `services/settings_actions.py:34`
  - `comeni_ai/tool_policy.py` (`HOSTED`)
- Create: `packages/mendel-api/src/mendel_api/routes/kinds.py`, registered in `main.py` with
  `prefix="/api"` as `registry_routes` is; and `packages/mendel-api/tests/infrastructure/test_kinds_route.py`
- Modify: `packages/mendel-api/tests/infrastructure/test_openapi.py:32` (add `readKinds`)
- Create: `frontend/src/kinds.ts`. Modify `frontend/src/preferences/providers.ts`,
  `ConnectionSetup.tsx:66,75,146,165` and `ConnectionSetup.test.tsx`.

**Interfaces:** Produces:
- `Provider`, an ABC with the class attributes in the spec, `prefix(self, server: str) -> str`,
  `headers(self, key) -> dict`, and `host(self) -> str | None`.
- The providers `OllamaProvider`, `LmStudioProvider`, `OpenAIProvider`, `AnthropicProvider`,
  `GeminiProvider`, `OpenRouterProvider`, `ChatGptProvider` and `CustomProvider`; the registry
  `PROVIDERS`; and `provider_of(id) -> Provider`.
- `ProviderView{id, label, category, mark, server, endpoint, detail, docs, key_url, probed,
  detects}` and `MendelKinds{providers}`.
- `GET /api/kinds`, operation `readKinds`.
- `probe.listed(endpoint: str, provider: Provider, server: str, key: str | None = None) -> list[str]`.
- TypeScript `useKinds()`.

- [x] **Failing tests.**
  - `test_providers.py::test_the_catalogue_offers_every_provider`: the options equal
    `[(p.id, p.label) for p in PROVIDERS]`.
  - `test_providers.py::test_custom_prefix_follows_its_server`: `ollama` gives `ollama_chat/`,
    and anything else gives `openai/`.
  - `test_provider_dialects.py::test_every_provider_prefix_has_a_dialect`, in comeni-ai, which
    depends on comeni-core: `dialect_of(p.prefix(p.server) + "m")` is not `GENERIC` for any
    provider.
  - `test_kinds_route.py`: the served list equals `PROVIDERS`; `/discover` refuses `"chatgpt"`
    with the coded message and accepts every probed id.
  - Vitest: `ConnectionSetup` renders its presets from a served fixture.
- [x] Run. Expected: `ModuleNotFoundError`; 404.
- [x] Implement:
  - The id is `lmstudio` everywhere.
  - Declare a diagnostic for an unknown provider id, and regenerate the diagnostics reference.
- [x] `make client`; `make test`; frontend. Served surface, architecture.
- [x] Browser check: Settings → Models → Add a connection. Check every preset, detection for
  Ollama and LM Studio, and an API-key provider's discovery.
- [x] Guard `tests/guards/test_providers.py`:
  - no `provider ==` comparison in `packages/*/src` outside `providers.py`;
  - no `.provider ===` comparison in `frontend/src` outside generated code.

  Ledger row.
- [x] Commit: `refactor: one class per model provider, read by the browser`.

### Task 10: Model-call purposes carry their words (X15 purposes)

**Files:**
- Modify: `packages/mendel-api/src/mendel_api/authoring/types.py:78-91` (`Purpose.words`),
  `routes/authoring.py:28-40` (`AuthoringCallView.purpose_words`);
  `frontend/src/build/living/format.ts:27-40`, `CallPanel.tsx:46`
- Create: `packages/mendel-api/tests/authoring/test_purpose_words.py`

**Interfaces:** Produces `Purpose.words -> str` and `AuthoringCallView.purpose_words: str`. An
undeclared stored purpose reads as its id.

- [x] **Failing tests.**
  - `test_every_purpose_has_words`: each member's words are nonempty, `AGENT` and `COMPACTION`
    among them.
  - `test_an_old_purpose_reads_its_id`.
  - Vitest: the call panel shows `purpose_words`.
- [x] Run. Expected: `AttributeError`; the panel shows "agent".
- [x] Implement; delete `PURPOSE` and `purposeWords`.
- [x] `make client`; `make test`; frontend. Served surface, architecture.
- [x] Browser check: the model-call panel after a build turn.
- [x] Commit: `fix: every model call's purpose is said in words`.

### Task 11: Forge piece kinds recognise themselves; the workshop proves and scaffolds each (X15 forge)

**Files:**
- Modify: `packages/mendel-forge/src/mendel_forge/pieces/kinds.py:93-111` (the `PieceKind`
  Protocol gains `matches`, `work`, `pairs_with`); `pieces/scaffold.py` (`MeasuringKind`
  implements them); `pieces/measuring.py` (`CodeMeasurerKind.matches`); `pieces/tool.py`
- Create: `packages/mendel-forge/src/mendel_forge/workshop/proofs.py`
- Modify:
  - `workshop/prove.py:188-250`: move the code into `proofs.py` and delete `PROVERS`
  - `workshop/cli.py:21-60`: `CliShape`, `CLI_SHAPES`
  - `workshop/service.py:116,163,184`
  - `packages/mendel-api/src/mendel_api/services/forge/work.py:260-265`
- Create: `packages/mendel-forge/tests/test_kind_behaviour.py`, `tests/guards/test_forge_kinds.py`

**Interfaces:** Produces:
- On the Protocol: `PieceKind.matches(self, declaration: dict) -> bool`, `PieceKind.work: str`,
  and `PieceKind.pairs_with: frozenset[KindName]`.
- `Proof`, an ABC with `kind`, `prove`, `prove_on` and `record_missing`.
- The proofs `FormatProof`, `CodecProof`, `CodeMeasurerProof` and `ToolProof`, in
  `PROOFS: Mapping[KindName, Proof]`.
- `CliShape`, an ABC with `kind`, `add_arguments` and `spec_from`, in
  `CLI_SHAPES: Mapping[KindName, CliShape]`.
- Consumes `prove._run`, or plan 3's launcher if plan 3 has landed.

- [x] **Failing tests.**
  - `test_kind_behaviour.py::test_every_kind_has_a_proof`: `set(PROOFS) == set(KINDS)`.
  - `test_kind_behaviour.py::test_every_creatable_kind_has_a_cli_shape`:
    `set(CLI_SHAPES) | {KindName.TOOL} == set(KINDS)`.
  - `test_kind_behaviour.py::test_cli_specs_are_unchanged`: for each shape, `spec_from` of a
    parsed command line equals today's `_spec` output, recorded first.
  - `test_kind_behaviour.py::test_a_tool_measurer_is_not_a_code_measurer`: `matches` refuses
    `by: tool` for `CODE_MEASURER`.
  - `test_every_kind_has_work`: `works_of` covers every registered kind.
  - Guard: an `ast` scan of `packages/mendel-forge/src` and `mendel_api/services/forge` for
    comparisons with `KindName.*` or the kind strings, and for `data.get("by")`, outside
    `pieces/`, `proofs.py` and `cli.py`'s shapes.
- [x] Run `uv run pytest packages/mendel-forge/tests/test_kind_behaviour.py tests/guards/test_forge_kinds.py -q`,
  after confirming the forge tests have no database fixture. Expected: `ImportError`; the guard
  lists the ladders.
- [x] Implement:
  - Each registry is built from its classes, with an import-time coverage assertion.
  - The CLI's `choices` are `sorted(CLI_SHAPES)`.
  - `WORK` is built from `KINDS` and `kind.work`.
- [x] Run the forge tests and `make test` (for `work.py`). Expected: pass.
- [x] Ledger row (break: restore the `_spec` ladder). Commit:
  `refactor: a forge piece kind recognises itself; the workshop proves each kind`.

### Task 12: Every report block and cell renders itself (X15 report, P4-2 #6)

This task owns the Markdown report's Download block; plan 3 no longer does.

**Files:**
- Create: `packages/comeni-report/src/comeni_report/text.py` (`escape`, `row`, moved from
  `render/markdown.py`)
- Modify: `packages/comeni-report/src/comeni_report/sections/base.py` (each block's and each
  cell's `markdown`), `render/markdown.py:1-50`, `templates/report.html.j2:15-53`
- Create: `templates/blocks/<kind>.html.j2` (seven files) and `templates/cells/<kind>.html.j2`
  (four files)
- Modify: `comeni_report/facts.py:260` and `sections/settings.py:14`: compare with
  `DecisionKind` members. Check each against the code first; they were leads, not findings.
- Create: `packages/comeni-report/tests/test_every_block_renders.py`

**Interfaces:** Produces:
- `<Block>.markdown(self) -> list[str]` on `Paragraph`, `Subheading`, `Items`, `Table`,
  `Figure`, `Definitions` and `Download`.
- `<Cell>.markdown(self) -> str` on `Text`, `Link`, `Code` and `Badge`.
- `text.escape(text: str) -> str` and `text.row(cells: list[str]) -> str`.
- The templates `blocks/{kind}.html.j2` and `cells/{kind}.html.j2`.

- [x] **Record first:** render the existing report fixtures to HTML and keep the bytes in the
  scratchpad.
- [x] **Failing tests.**
  - `test_every_member_renders`: for each class in the `Block` and `Cell` unions, it defines
    `markdown` itself, its template exists, and one instance renders to nonempty Markdown and
    HTML.
  - `test_the_download_block_is_kept_in_markdown`: a section with only a `Download` renders its
    filename.
- [x] Run `uv run pytest packages/comeni-report/tests/test_every_block_renders.py -q`. Expected:
  fails on `Download` and on the missing templates.
- [x] Implement:
  - Move each branch into its class.
  - Includes use whitespace control (`{%- include … -%}`).
  - `sections/base.py` imports `text.py`, never `render/`.
- [x] Run `uv run pytest packages/comeni-report/tests -q`, then compare the HTML with the
  recorded bytes. Expected: identical.
- [x] Commit: `refactor: each report block and cell renders itself, so none is dropped`.

### Task 13: The server says what an input rule means (X19 input rules)

Plan 1 lands first: it edits `constraints.py:290-296`.

**Files:**
- Modify: `packages/comeni-core/src/comeni_core/declared/constraints.py`:
  - `RuleShape`, `RULE_SHAPES`
  - absorb the `GroupKind` branches at `:78,83,170,172,249`
- Modify: `packages/mendel-api/src/mendel_api/services/build.py:356-372,557-…`
  (`InputRule.heading`, `.tag`; the port view's `blocked_by`, `brings`)
- Modify: `frontend/src/analysis/build/OptionalInputs.tsx:16-66`,
  `frontend/src/build/living/LivingCanvas.tsx:223-227` and their tests
- Create: `packages/comeni-core/tests/test_rule_shapes.py`

**Interfaces:** Produces:
- `RuleShape`, an ABC with `kind`, `heading`, `tag(names)`, and
  `blocks(when, names, port, in_use) -> str | None`.
- `brings(when, names, port) -> list[str]`; for the group shapes, also `rows(group) ->
  list[ConstraintRow]` and `sentence(group) -> str`.
- The shapes `Requires`, `Forbids`, `OneOf`, `AnyOf` and `AllOrNone`, in
  `RULE_SHAPES: Mapping[str, RuleShape]`.
- `InputRule.heading: str | None` and `InputRule.tag: str`.
- On the port view: `blocked_by: str | None` and `brings: list[str]`.

- [x] **Failing tests.**
  - `test_rule_shapes.py::test_every_rule_kind_has_a_shape`: the keys equal `GroupKind`'s values
    plus `requires` and `forbids`.
  - `test_rule_shapes.py::test_groups_expand_as_before`: `rows` and `sentence` match today's
    `rows_of` and `group_sentence` for every group in the registry's contracts.
  - `test_rule_shapes.py::test_blocked_and_brought_match_the_browser`: a table taken from
    `OptionalInputs.test.tsx`'s cases gives the same `blocked_by` and cascade.
  - Vitest: `OptionalInputs` renders `heading`, disables a port that has `blocked_by`, and
    switches `brings` with it, from served fields only.
  - Guard addition in `tests/guards/test_rule_shapes.py`: no `GroupKind.` comparison in
    `constraints.py` outside the shape classes.
- [x] Run. Expected: `ImportError`; vitest fails on the missing fields.
- [x] Implement. Take the words from today's `GROUP_WORDS` and `brokenOf` ("Pick exactly one",
  "needs {names}"). Keep one wording per kind, and record the other in the ledger as removed.
- [x] `make client`; `make test`; the pure comeni-core tests; frontend. Served surface,
  architecture.
- [x] Browser check: the Step tab of a tool with groups and requires rules, and the canvas card
  tags.
- [x] Ledger row; commit: `refactor: the server says what a tool's input rules mean for each input`.

### Task 14: The browser keeps no kind table (X7-X19 guard)

**Files:**
- Create: `tests/guards/test_browser_reads_kinds.py`
- Modify: `tests/fixtures/guard-ledger.md`, `docs/notes/now.md` (status), `CHANGELOG.md`

- [x] **Failing test first, against a planted copy.**
  `test_no_kind_table_in_the_browser` scans `frontend/src/**/*.ts(x)`, outside `api/`,
  `wiener/api/` and `*.test.*`, one family at a time and in context, not for bare words:
  - **Phases:** a comparison of `.phase` (or a variable typed `RunPhase`) with a phase literal,
    or a `Record`/object literal with two or more phase ids as keys.
  - **Runners:** `.kind` compared with a runner id, or an object literal keyed by two runner ids.
  - **Sources:** the same, with source ids.
  - **Providers:** `.provider` compared with a provider id, or an array of objects with
    `id: "<provider id>"`.
  - **Outputs:** a regex over file names returning a served output kind.

  The ids come from the registries (`RunPhase`, `runners.KINDS`, `SOURCE_KINDS`, `PROVIDERS`),
  each asserted nonempty. `Purpose` and the output kinds' ids are not scanned as bare words
  (`chat`, `table` and `log` are ordinary words). `EXCEPTIONS: dict[str, str]` gives each allowed
  hit a reason: `build/useGate.ts:15` (a gate's states), `home/progress.ts:44` (a progress
  state), and route paths.
- [x] Plant `const X = { awsbatch: "AWS Batch", ssh: "SSH" }` in a scratch component, see the
  guard fail, remove it; ledger row.
- [x] Run `make check` (which runs every guard through `make test`). Expected: pass.
- [x] Full browser walk at both viewports: Settings (runners, sources, models), a build chat turn,
  the Step tab, a run from start to end, its outputs, the home bands, Jump.
- [x] Commit: `test: the browser reads every kind from the API`.

---

## Review rulings

I verified each finding in `.superpowers/audit-4/plan2-review.md` against the code before acting
on it.

- **C1-C6, I1-I12:** I accepted all of them as written, with these choices:
  - **C1:** option (a), text settings, because (b) keeps a second copy of each label.
  - **C5:** the first claimant wins, because the overlap is part of today's rule.
  - **I12:** purpose words go on `AuthoringCallView`. Providers keep `GET /api/kinds`, because
    `ChoiceOption` (`declare.py:79-85`) holds only `value`, `label` and `designed`.
- **I6:** accepted. It adds two registries keyed by kind (`PROOFS`, `CLI_SHAPES`) beside
  `KINDS`, which the audit warned against. This is allowed because each registry is built from
  its own classes with an import-time coverage assertion, and a missed kind fails at import,
  not silently.
- **M2: I ruled against moving RunOn's sentences to a served `Copies.says`.** It would move byte
  formatting to the server, and plan 3's formatter work (X13) owns that. Task 3 makes the
  sentences branch on `remote` only.
- **M4:** accepted for the scheduler words. `emit.py:1370`'s `'awsbatch'` stays out of scope: it
  is the compiler, not a kind table, and moving it needs a runner-to-executor contract.
- **M3, M5-M12:** accepted.
- **"Not reached" leads:** `facts.py` and `settings.py` are taken into Task 12 because they are
  in its package. `ProposalPage.tsx`, `ToolFilters.tsx` and `Measurers.tsx` stay out: they are
  leads, not findings, and they do not mirror a server kind registry.

## Ledger

Record deviations here as tasks run.

- Task 1: complete (`f506cf18`). Ruling: a cancelled run's words are "Stopped", not the plan's
  "Cancelled" — the screen and the report already say *stopped*, and the Stop button names it —
  cost: none. Ruling: the guard also reads `RunPhase.X.value`, how `retention.py` spelled its set;
  seven copies were listed (not nine: plan 3 had already removed the projection's).
- Task 2: complete (`b1b42583`). Ruling: browser tests read `testing/wiener-kinds.json`, the
  route's answer recorded and held equal to it by `test_the_browser_tests_read_what_is_served`,
  served to every test by `setupTests.ts` — so no test file restates a phase's words. Ruling: two
  copies the plan did not list were removed too: the run page's own `dotOf`/`inkOf` (which drew a
  queued run purple where Jump drew it grey) and `ConsolePage`'s `TERMINAL`; Jump's run detail is
  the phase's words, not its id. Ruling: words that were said only here now come from the phase:
  the home band says *queued* rather than *waiting*, *the last run: went wrong* / *lost*, and a
  tool test that ran into trouble says *Went wrong* — cost: wording, checked by nobody yet.
  Browser check at 1440×900 and 390×844 **not done**: it needs `make dev`, which migrates the
  operator's database; owed with the walk.
- Task 3: Ruling: a kind's fields are read from its config (`Kind.fields`, a property), not
  declared beside it, so a field added to a config reaches the form; Azure's form now asks for the
  container after the storage account it lives in (the config's order) — cost: one field moves.
  Ruling: each runner also gives `how_it_runs()`, the run sheet's sentence, so the browser keeps no
  per-kind sentence (the plan had `RunOn` branch on `remote`, which cannot tell a cluster from
  Batch). Ruling: the scheduler wording is the catalogue's options (`Slurm`, `PBS Pro`, `LSF`,
  `Grid Engine`, `No scheduler`), which `SCHEDULER_LABEL` reads — a summary that said *on the host
  itself* now says *No scheduler*. Ruling: the run page asks `RunnersPage.default` for "this
  machine", not the literal. Left: `useSend`'s `runner = "local"` default argument and a tool
  test's `executor: "local"` (the forge tests on this machine by design). Browser check owed.
  Correction (task 4): the task 3 guard's Python half was written after its fix, so it was seen
  to fail only on the deliberate break; the ledger row now says so.
- Task 4: Ruling: the two key spellings live in `wiener_api/keys.py`, not in `sources.py` —
  `sources.py` imports the runners package, so a runner importing it back would be a cycle.
  Ruling: a kind's label is `kind_label` (`self.label` is the source's own name), and each source
  view carries it, so the form looks up no table. `Runner.reads` is `None` for a place that reads
  any kind (this machine, a cluster). The guard was widened after the fix, so it was seen to fail
  only on the deliberate break. The form's prefix-stripping `helpOf` is gone: no help text carries
  "AWS:"/"Azure:"/"SSH:" any more. Browser check owed.
- Task 5: Ruling: the classifier's tests were written with it, not before, so they were not seen
  to fail; the defect they cover is the browser's old rule (`n.includes("/")` filed every file in a
  folder as an index), which a Python test cannot run — the served-kinds test did fail first.
  Ruling: each kind also says whether it `feeds` a later step, for the preview's *made from* list,
  which excluded logs and indexes (not the same set as `result`). Ruling: a binary file's words
  (*BAM · binary*) sit with its badge, the browser's look table. Browser check owed.
- Task 6: Ruling: the checking helpers (`_type`, `_tool`, …) moved with the handlers into
  `change_kinds.py`, since the handlers call them and `changes` imports the handlers; `changes`
  keeps its four functions and `restore`, now one line each. Ruling: `observation` keeps its words,
  *selected the evidence for …*; its class says them instead of the old fall-through default.
  Ruling: `units` and `tables` share `_InputFlag` (field, refusal, the two sentences), and the five
  intent kinds share `PortChoice` (`family`, `key`, held, write). The sentences were recorded in
  the tests' own setup before the change (31 changes) and hold. The pin test failed on the old
  code: a retraction for other states was said to retract something.
- Task 7: Ruling: four families beyond the plan's ten — `NAME`, `ASK`, `COMMAND`, `TESTS` —
  because `name_pipeline`, `ask` and `suggest_command` write nothing yet are not reads, and the
  forge's `run_tests` queues tests; `UNKNOWN` (a tool no longer there) says *used a tool*, never a
  change. Ruling: each tool's words format with its call's arguments (`Tool.said`); the forge's
  `propose_items` reads `{count}`, which its annotate adds. Ruling: the page's tool calls get
  `family` and `writes` from the toolset as they are served (`Toolset.shown`, in the session view,
  the forge view and both streams), so nothing new is stored and an old conversation reads the
  same. Ruling: browser tests and the no-server fake read `testing/tool-families.json`, the
  toolsets' answer held equal to them by a test. The forge's `Mark` (a turn marker) clashed with
  the data `Mark`, imported as `DataMark` there. The summary test failed on the old `summary.ts`
  (*Made 3 changes* for three reads); the Python family tests were written after the code. Browser
  check owed.
- Task 8: Ruling: a sixth dialect, `ClaudeElsewhereDialect` (`claude…`, `bedrock/anthropic`,
  `vertex_ai/claude`, `openrouter/anthropic/`): marked for the cache like Anthropic's own ids, but
  with no enforced format, which only `anthropic/` had — giving the others `AnthropicFormat` would
  have changed how they are called. The structured path now marks those ids too, as the chat path
  already did (X16). Ruling: `ChatGptDialect.fixed = {"temperature": 1.0}`, applied when a
  `ModelAccess` is built, from the settings form's own note that a reasoning model refuses
  temperature 0; issue #457 itself is the subscription change. The browser's two rules that added
  `temperature: 1` are gone. Whether OpenRouter's Claude honours the cache marks is still unchecked
  (it was marked before too). The prefix tests were written before the code (they failed on the
  import); the both-paths test was not run against the old code. Browser check owed.
- Task 9: Ruling: a provider also says whether it is `custom` (the person gives its address), and
  the view carries its `prefix` at its own server, because the setup form asked `id === "custom"`
  and used the prefix to show model names. Ruling: a custom server that says it is hosted now lists
  its models as `openai/…`, where the probe gave them no prefix. Ruling: the catalogue offers each
  provider's own label, so *Custom* reads *Custom server*, as the setup cards already said; the
  settings menu's golden file moved by that one word. Ruling: `host()` reads the address without
  `urllib` (comeni-core's purity allowlist has none). One diagnostic, `MI0236`, refuses an unknown
  provider or one whose models cannot be listed or looked for. Browser tests read
  `testing/mendel-kinds.json`, held to the route. Browser check owed.
- Task 10: Ruling: words written for the four purposes the browser had none for — `agent`
  *working on your pipeline*, `compaction` *summing up the conversation*, `characterise_family`
  *describing a kind of data*, `characterise` *describing your data* (the last two have no caller
  left in mendel-api; the words are read from their names). The purpose test failed first; the
  panel test failed on the old panel, which showed *agent*. Browser check owed.
- Task 11: Ruling: the callers ask `PROOFS[ref.kind]` directly; `prove`, `prove_on` and
  `record_missing` left `prove.py`, which keeps its helpers, rather than becoming one-line
  pass-throughs (the tests got two small local helpers). Ruling: a `CliShape` has `spec_from` and
  its kind's `fields`, not `add_arguments`: the flags are shared on `new`, so the command line is
  unchanged; its choices come from `CLI_SHAPES`. Ruling: whether a piece is a tool is asked as
  `kind_of(...).work == "tool"`, in the forge work and in three places in
  `services/forge/proposals.py` the guard found that the plan did not list. The spec test holds
  the three specs recorded from the old `_spec`. The kind tests failed first on the missing
  module; the guard was written after the fix.
- Task 12: The record-first step is met by the existing golden files: `example.html` came out
  byte-identical, and `example.md` gained only the Download line it had been dropping. Ruling: the
  Markdown Download names the file and says it is attached to the HTML report (the file itself is
  not pasted). Ruling: the plan's two leads (`facts.py:260`, `sections/settings.py:14`) compare the
  report's own decision kinds, `tool` and `setting`, which are not `DecisionKind` members
  (`param`, `producer`, `source`, `fact`); left as they are. The block test failed first (12
  cases).
- Task 13: Ruling: no registry contract declares a group, so the expansion was recorded from the
  test fixture with one group of each kind (`group-rows.json`), before the change. Ruling: the
  shapes also answer `needs`, `needed_by` and `not_with`, and a group its `control` (`one`, `any`,
  `all`), so the Step tab compares no rule kind; the browser maps a control to its widget, as it
  maps a tone to a colour. Ruling: both wordings are kept, one per role: the group heading
  (*Pick exactly one*) on the Step tab, the tag (*pick one input*) on a broken card. A port's
  *needs* now reads as one line listing what it needs, not one line per rule. Browser tests read
  `testing/optional-inputs.json`, the Step tab's cases run through `ports_with_rules`. The core and
  vitest tests failed first. Browser check owed.
- Task 14: the guard's exceptions are named with their reasons: a gate's states (`useGate.ts`), a
  step's own states (`Steps.tsx`) and the run's task counts (`useRuns.ts`, `fixtures.ts`), which
  share words with phases. The plan's `home/progress.ts:44` exception is not needed: it now reads
  the served phase. The full browser walk at both viewports is **owed**: it needs `make dev`, which
  migrates the operator's database.

## Open

1. **ChatGPT temperature.** P4-1 F7 did not check whether the ChatGPT route refuses temperature
   0. Confirm from issue 457 before setting `ChatGptDialect.fixed` (Task 8).
2. **`openai/anthropic/…` (the OpenRouter preset's Claude ids)** belongs to `OpenAIDialect`, so
   it gets no cache marks, as today. Whether OpenRouter's OpenAI-shaped route honours Anthropic
   cache marks is unverified; until it is, nothing changes.
3. **Words not yet chosen:**
   - the five new tool phrases, `READ`'s phrase and `UNKNOWN`'s (Task 7)
   - the older `Purpose` members' words (Task 10)
   - which input-rule wording stays (Task 13)
   - the one SSH scheduler wording (Task 3)

   Each is a short choice for the person executing the plan.
4. **Where live tool-call events are built for the browser.** Task 7 assumes live and stored
   events both pass through the route's `ToolCallEvent` builder (`authoring_chat.py:181,257`).
   Confirm the streaming path before Task 7.
5. **Not read:** `services/changes.py:215-320` line by line, `RunOn.tsx` in full,
   `ConnectionSetup.tsx`, the Jinja template beyond the lines cited.

### Final review (2026-12-25)

A fresh reviewer read `f506cf18^..fde9c9f2`, running old and new code side by side (model calls for
16 ids × 4 addresses, 41 change sentences, runner and source fields and keys, ended-ness, the probe,
outputs, the forge CLI). Nothing critical, and no unintended behaviour change.

- Final: fixed the browser guard was too narrow (it matched `.phase === "…"` and one-line tables
  only, so the old `phases.ts`, `TERMINAL`, `ENDED` and multi-line `Record`s passed). It now scans
  whole files for comparisons on a phase, kind, runner or provider value, `case`, lists and Sets,
  and multi-line tables, counting a list or table only with an id no other state uses; exceptions
  name a line, not a file. `test_every_planted_shape_is_caught` holds the reviewer's eight shapes
  and failed on the old guard; on the browser before plan 2 the guard now finds 79 hits in 17
  files. It also found `ConsolePage.tsx` opening the assistant on `phase === "failed"`, now the
  served tone `wrong` (so a lost run opens it too).
- Final: fixed (minor) a ChatGPT choice tuned to temperature 0 was sent 0, as a copy skips
  validation — `ModelAccess.model_copy` keeps the dialect's fixed settings;
  `test_a_tuned_copy_keeps_the_fixed_temperature` RED→GREEN.
- Final: fixed (minor) the served vocabularies retry like any query, so one failed read no longer
  leaves every phase without words; the place-to-run form takes the first served kind each render,
  so it never saves an empty kind.
- Final: fixed (minor) literal ids outside their owners: the report's and Wiener's repository
  phase comparisons use `RunPhase`, the ChatGPT model prefix is `ChatGptProvider.listed`, a
  connection with no provider is saved as the served custom one.
- Final: Ruling: a registered tool test's optimistic `phase: "queued"` row and its
  `executor: "local"` stay — the row lasts until the next poll, and the forge tests on this machine
  by design — cost: two literals.
- Final: minor (deferred): `analysis/run/fixtures.ts` hand-writes a runner view not held to its
  source as the four `testing/*.json` recordings are.
- Final: minor (deferred): the output index rule is name-based — `star/genome/SAindex` is *other*,
  `sample_index/x.tsv` *index*; nf-core's STAR index folder is named `star/`.
- Final: minor (deferred): a bare model id `ollama` with no slash no longer counts as local.
- Not judged by the review: layout at both viewports (the walk is owed), OpenRouter's cache marks.
