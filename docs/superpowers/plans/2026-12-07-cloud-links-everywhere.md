# Cloud links everywhere: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (CLAUDE.md: execute the
> agreed plan yourself). Steps use checkbox (`- [ ]`) syntax.

**Goal:** Cloud files reach Nextflow as signed links at every place except Batch, and new
pipelines always read samples from a sample sheet. The input form is a strategy, not a flag.

**Architecture:** Each package that acts on the input form gets one strategy table:
- the compiler: `inputs.FORMS`;
- Mendel: `bindings.BINDINGS`.

On the Wiener side, signing is a `DataSource` method, and what each place hands Nextflow for a
cloud object is a `Runner` hook (`cloud_input`).

**Tech stack:** Python 3.12/3.13, pydantic, Jinja2 (emit), boto3 (presign), azure-storage-blob
(SAS), moto and Azurite in tests.

**Spec:** `docs/superpowers/specs/2026-12-07-cloud-links-everywhere-design.md`. Issues: #655
(#648–#654).

## Global constraints

- `pipeline.yml` `input_form` keeps its values `direct` and `samplesheet`: no `SCHEMA_VERSION`
  bump.
- A saved `DIRECT` pipeline emits byte-identical `main.nf` and `nextflow.config`.
- `LINK_TTL = 7 days` (604800 s).
- No key value is ever written to a run's folder, a session file, or the cluster.
- After task 2, no module under `packages/*/src` **compares** `input_form` (`input_form is`,
  `is not`, `==`) except `comeni_core/artifact/pipeline.py` (validation). Strategy tables key on
  `InputForm.X` and Wiener reads `.value` as data; neither is a comparison.
- `make verify` runs before the PR (emission changes).

## Review focus

1. **A cloud sample sheet cell next to a local file cell in one row.** Each is placed by its own
   rule: the link for the cloud file, `place_file` for the local one.
2. **A link to an object whose key has spaces or `+`.** It must be URL-encoded once and still
   read. Test in task 4.
3. **A saved `DIRECT` pipeline with cloud samples on this machine.** It keeps working with keys
   and a pattern. Regression test in task 4.
4. **A source whose keys are wrong.** Presigning is computed locally and never fails on bad keys,
   so launch reads one byte of one named object per source (`store.head(key, 1)`) before
   spawning, and refuses naming the source. Never half-staged. Test in task 4.
5. **A one-input pipeline with a single-end sample** (one file per row). The sheet emits
   `file(row.<col>)` with no second column. Test in task 3.

---

### Task 1: Compiler input form as a strategy (#648), with no behaviour change

**Files:**
- Create: `packages/mendel-compiler/src/mendel_compiler/groovy.py`. Moved verbatim from
  `emit.py`: `_render_literal`, `_channel_name`, `_render_meta`, `_with_meta`, `_optional`,
  `_study`, `_table`, `_as_value` and `_groovy_text`.
- Create: `.../mendel_compiler/sheet.py`. Moved verbatim from `emit.py`:
  - lines 339–650 except the `groovy.py` names: `SAMPLESHEET`, `SAMPLE_COLUMN`,
    `_from_samplesheet`, `_files`, `_cells`, `_references`, `_keys`, `_group_sizes`, the cell
    helpers, `UNIT_COLUMN`, `_no_units_twice`, `_merging`, `_outputs_read` and
    `_no_duplicate_ids`;
  - lines 1336–1421: `STUB_SAMPLESHEET`, `STUB_SAMPLES`, `stub_samplesheet`,
    `TEST_SAMPLESHEET`, `test_samplesheet` and `_test_cell`.
- Create: `.../mendel_compiler/inputs.py`.
- Modify: `emit.py`:
  - `_entry_channels`, `entry_params`, the test profile and the stub profile go through
    `form_of`;
  - keep re-exporting `entry_params`, `test_profile_missing`, `TEST_SAMPLESHEET`,
    `STUB_SAMPLESHEET`, `stub_samplesheet` and `test_samplesheet` for existing callers.
- Modify: `gates.py` (`materialise_test_samplesheet`, `materialise_stub_data`), `readme.py`
  (`_your_inputs` and the test note) and `packages/mendel-api/src/mendel_api/services/bundle.py`.
- Test: `tests/emit/test_inputs.py` and `tests/guards/test_input_form_branches.py`.

**Interfaces (produces):**

```python
class SampleInput(ABC):
    form: ClassVar[InputForm]
    def channels(self, pipeline) -> list[tuple[str, str]]: ...      # entry channels for per-sample + study
    def merging(self, pipeline) -> tuple[Pipeline, list[str]]: ...   # Direct: (pipeline, [])
    def entry_params(self, pipeline) -> list[str]: ...
    def test_param(self, name: str, pipeline) -> str | None: ...     # rhs override, None = default test_data
    def stub_param(self, name: str, pipeline) -> str | None: ...     # rhs override, None = stub-data/<name>.txt
    def test_files(self, pipeline) -> dict[str, str]: ...            # filename -> text; Direct {}
    def write_stub_fixtures(self, workdir: Path, data: Path, pipeline) -> set[str]: ...  # params covered
    def readme_inputs(self, pipeline) -> str: ...
    def readme_test_note(self) -> str: ...
FORMS: dict[InputForm, SampleInput]
def form_of(pipeline) -> SampleInput
```

The two pairs `sampleA` and `sampleB` stay in `DirectInput.write_stub_fixtures`, comment kept.

- [x] Step 1: Write `test_inputs.py`:
  - `FORMS` keys are exactly `set(InputForm)`;
  - `form_of(p).form is p.input_form`;
  - `DirectInput().test_files(p) == {}`;
  - `SheetInput().test_files(p)` has `TEST_SAMPLESHEET` as its key.
- [x] Step 2: Write the guard. It greps `packages/*/src` for `input_form is|input_form ==` and
  asserts the list is empty, with an allow-list of `comeni_core/artifact/pipeline.py` and,
  **until task 2**, `mendel_api/services/data/bindings.py`. It must fail now (emit, gates,
  readme, bundle): record that in `tests/fixtures/guard-ledger.md`.
- [x] Step 3: Run both tests and see them fail.
- [x] Step 4: Move the code into `groovy.py` and `sheet.py` verbatim, then write `inputs.py`.
  Rewire the callers.
- [x] Step 5: Run `uv run pytest tests/emit tests/golden tests/guards -q`. Every golden must
  pass **unchanged**.
- [x] Step 6: Commit `refactor(compiler): the input form as a strategy (#648)`.

### Task 2: Mendel sample binding as a strategy (#649), with no behaviour change

**Files:** modify `packages/mendel-api/src/mendel_api/services/data/bindings.py`. Test:
`tests/.../test_bindings.py` (the existing file), plus the guard from task 1.

**Interfaces:**

```python
class SampleBinding(ABC):
    def bind_channel(self, channel, mine: list[dict], params: dict, rows: dict, missing: list) -> None: ...
    def finish(self, pipeline, kept, rows, columns, params, missing) -> None: ...   # Staged: no-op
BINDINGS: dict[InputForm, SampleBinding]   # DIRECT: StagedBinding, SAMPLESHEET: RowBinding
```

- `StagedBinding.bind_channel` holds today's lone-file refusal and the `{"stage": …}` branch.
- `RowBinding` holds the row filling and the header block, lines 120–145.

- [x] Step 1: Run the existing bindings tests and confirm they pass before the change.
- [x] Step 2: Remove `bindings.py` from the guard's allow-list and see the guard fail on its two
  comparisons (ledger).
- [x] Step 3: Make the change, then run the bindings tests and the guard. Both pass.
- [x] Step 4: Commit `refactor(data): sample binding as a strategy (#649)`.

### Task 3: Every new pipeline reads a sample sheet (#650)

**Files:**
- `packages/comeni-core/src/comeni_core/artifact/materialise.py`: `_form` returns `SAMPLESHEET`
  when any channel has `grain is Grain.SAMPLE`, else `DIRECT`.
- Goldens under `tests/golden`.
- `tests/regressions/test_fan_out.py`.
- `CHANGELOG.md`.

- [x] Step 1: The `DIRECT` freeze already exists: `packages/mendel-compiler/tests/test_emit.py`
  `test_matches_the_golden_file` and `test_the_config_matches_its_golden_file` build the spine
  `Pipeline` directly (default `input_form = DIRECT`) and compare against `tests/golden/spine/`.
  Confirm they pass, and that they still pass, unchanged, after step 3.
- [x] Step 2: Write the test `test_one_input_is_a_sheet`. Materialise a one-input analysis and
  assert `input_form is InputForm.SAMPLESHEET` and `"splitCsv"` in `emit(p)`. Also write
  `test_single_end_sheet`: one file per row, so the emitted text has `file(row.` once for that
  channel. Both fail.
- [x] Step 3: Change `_form`. Goldens are hand-written files, with no update command: for each
  failing golden that comes from `materialise` (such as `tests/golden/example/main.nf`, read by
  `tests/artifact/test_starter.py`), write the new `emit` output over it. Read the diff and check
  that only the per-sample channel lines and the stub and test profile lines moved.
- [x] Step 4: Run `make check`, then `make verify`, which runs the stub gate through the sheet
  (`stub_samplesheet`, two rows).
- [x] Step 5: Add to CHANGELOG under Unreleased, comeni-core: "new builds of one-input analyses
  read a sample sheet; their digests change; saved files are untouched".
- [x] Step 6: Commit `feat(compiler): every new pipeline reads a sample sheet (#650)`.

### Task 4: Signed links (#651)

**Files:**
- `wiener_api/sources.py`: `DataSource.signed_link`, `S3Source` and `AzureSource`.
- `wiener_api/runners/store.py`, `s3.py` and `azure_blob.py`: `ObjectStore.signed_url(key, ttl)`.
- `runners/base.py`: `cloud_input`, plus cloud handling in `stage` and `_cell`.
- `aws.py` and `azure.py`: overrides.
- `services/launcher.py`: build `Sources`, pass them to `stage`, and only use
  `source_environment` for a `DIRECT` cloud pattern.
- `routes/runs.py` and `routes/runners.py`: the `cannot` computation.

**Interfaces:**

```python
LINK_TTL = timedelta(days=7)                                  # sources.py
class ObjectStore: def signed_url(self, key: str, ttl: timedelta) -> str
class DataSource:  def signed_link(self, uri: str, ttl: timedelta = LINK_TTL) -> str   # key_of(uri) then store.signed_url
class Runner:      def cloud_input(self, source: DataSource, uri: str) -> str          # base: source.signed_link(uri)
                   def stage(self, run, params, workdir, sources: Sources | None = None) -> dict
```

- `AwsBatchRunner.cloud_input` returns `uri` for S3, else a link.
- `AzureBatchRunner.cloud_input` returns `uri` for its own storage account, else a link.
- `reads_source` is renamed `reads_pattern(source) -> str | None`. It is asked only for the source
  of a saved `DIRECT` pipeline's cloud pattern (one folder, so one source):
  - `LocalRunner`: `None` (keys through `source_environment`, as today);
  - `AwsBatchRunner`: `None` for S3; `AzureBatchRunner`: `None` for its own account;
  - `SshRunner`: the refusal (task 5); base: a refusal.
- `cannot_read(sources)` becomes `cannot_read_pattern(source)`, which returns
  `reads_pattern(source)`. Named files never refuse, because links always serve them. The
  one-set-per-cloud check in `LocalRunner` is deleted: one pattern means one source.
- `SshRunner.stage` overrides `stage`: it takes and passes on the new `sources` argument.

- [x] Step 1: Write the tests.
  - Store contract on moto and Azurite: `httpx.get(store.signed_url(k, ttl)).content == body`.
  - A key with a space and a `+` reads.
  - A ttl of 1 s, then fetched after 2 s, returns 403.
  - `cloud_input` per runner.
  - `stage` turns an `s3://` sample sheet cell into an `https://` link on `LocalRunner`.
  - Guard: after `stage` plus `wrap` for local and SSH, no secret value appears in any file
    under the run's folder (ledger entry).
  - Regression: a saved `DIRECT` cloud pattern on `LocalRunner` still gets
    `source_environment`.
  - Launch with an unsignable source is refused, naming it.
- [x] Step 2: Run the tests and see them fail.
- [x] Step 3: Implement:
  - S3: `generate_presigned_url("get_object", ExpiresIn=…)`;
  - Azure: `generate_blob_sas(permission=BlobSasPermissions(read=True), expiry=…)`;
  - `MemoryStore`: `memory://<key>?ttl=`.
- [x] Step 4: Run `uv run pytest packages/wiener-api tests -q -k "store or source or runner or launcher"`.
  It passes.
- [x] Step 5: Commit `feat(wiener): cloud files reach Nextflow as signed links (#651)`.

### Task 5: The cluster reads cloud data (#652)

**Files:** `runners/ssh.py`: `reads_pattern` refuses a `DIRECT` cloud pattern with `MW0106` and
the text "this saved pipeline reads samples by a pattern, which
needs keys; rebuild it". Test: `tests/.../test_ssh_runner.py`.

- [x] Step 1: Write the tests.
  - A cloud sample sheet run's `ssh-inputs.json` lists no cloud file, and its CSV cells are
    `https://` links.
  - The session environment holds only `COMENI_SSH_KEY`.
  - A `DIRECT` cloud pattern is refused.
- [x] Step 2: Implement, run the tests, and commit
  `feat(ssh): a cluster reads cloud data through signed links (#652)`.

### Task 6: References from cloud storage (#653)

**Files:**
- `services/data/references.py` (`choose`): read through `files.file_of(stored["path"],
  settings.data_roots)`, using `.head(inspect.HEAD_BYTES)` and `.size()`.
- `routes/data.py` (`_measured_reference`): a cloud path is validated as `is_cloud`, recorded
  with `facts=[]`, and measured by the rescan the route starts.
- `services/data/scan.py`: the rescan measures references whose `facts` are empty.

- [x] Step 1: Write the tests with a stand-in `WienerSources`.
  - The agent chooses an `s3://` reference, and its facts are measured.
  - A by-hand add of an `s3://` reference leaves the API without a Wiener call; after the rescan
    job, its facts are present.
- [x] Step 2: Implement, run the tests, and commit `feat(data): references from cloud storage (#653)`.

### Task 7: Words (#654)

**Files:**
- `frontend/src/analysis/run/RunOn.tsx` (`doesLine`, `WhatHappens` facts).
- `docs/how-to/cloud-data.md`, `run-on-a-cluster.md`, `run-on-aws-batch.md` and
  `run-on-azure-batch.md`.
- `CHANGELOG.md`.

The new wording says three things:
- on Batch, steps read the bucket;
- on this machine and a cluster, Nextflow downloads each cloud file into the run's work folder,
  deleted with the run;
- links last 7 days.

The how-tos drop the three 0.0.2 limits.

- [x] Step 1: Write the Vitest case: `WhatHappens` for `LocalRunner` with `in_place > 0`
  mentions "downloads" and "7 days". It fails.
- [x] Step 2: Change the text. Run `npx vitest run && npx tsc -b` and `make check`. Look at the
  run page in a browser at desktop and phone widths.
- [x] Step 3: Commit `docs(run): how each place reads cloud data (#654)`. Then open one PR to
  main, "Closes #648 … #655".

## Done, and deviations (2026-12-08)

Every task is complete; `make check`, `make guards` and the slow lane (Nextflow 26.10.2) pass.
Deviations, each decided during execution:

- **`MD0229`** refused a sheet with fewer than two per-sample channels; it now refuses only a sheet
  with none (task 3).
- **The `DIRECT` freeze** is `tests/golden/spine-direct/` (the spine golden from before task 3)
  with a test forcing `DIRECT`, because `test_emit.py`'s spine golden materialises and so moved.
- **Two more strategy methods**, found where the form was re-derived: `declares_test_data` (the
  `test` profile looked up `input` as a channel param) and `is_column` (the forge's `params_for`
  had its own copy of the form rule).
- **A sheet's pair channel refuses one-file samples** when the run is sent, as a direct one did.
- **`Runner.reads_bucket`** decides `cloud_input` in the base, and feeds the copies preview's
  `downloads` count (task 7); `cannot_read` kept its name (now: sources read by pattern).
- **S3 signs with signature v4.**
- **The launch's one-byte read of each source happens before the run's row is locked** (final
  review).
- **Browser inspection of the run page wording** is deferred to the #645 walks (no reachable
  bucket and the dev database is down on this machine).
