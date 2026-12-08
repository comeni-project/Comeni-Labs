# Cloud files as signed links, and samples always in a sample sheet

Status: approved by the operator (2026-12-07) for 0.0.3, tracked in #655 (#648–#654). It follows 0.0.2's three limits, written into
the how-tos:

- an SSH cluster can't read cloud data;
- references come only from this machine;
- a run on this machine reads one set of keys per cloud.

## Intent

A lab's data in a bucket should be readable by every place a run can go. The keys should stay
where they are sealed today, in Wiener. The operator asked for the design that holds up long
term and keeps the compiler modular and object-oriented.

## What we know

- **Nextflow has no keys per bucket.** Its per-bucket S3 pull request (nextflow-io/nextflow#6584)
  was closed unmerged. Its Azure issue for more than one storage account (#4445) is open.
- **Nextflow reads a signed HTTPS link.** Tested on our image, Nextflow 26.10.2. It fetched
  `…/S1_R1.fq.gz?X-Amz-Expires=600&sig=…` with the query string intact, encoded characters
  included, and named the staged file `S1_R1.fq.gz`. Run events never keep a run's parameters
  (`wiener_core.events.admit` drops them), so a link stays in the run's folder and is deleted
  with it.
- **A pattern cannot run over links.** With one per-sample input, the compiler emits a
  `DIRECT` pipeline: `params.input` is a folder pattern that Wiener's staging fills with links
  named `S1_R1…`. With several per-sample inputs it emits `SAMPLESHEET`: a CSV, one row per
  sample. A link in a CSV cell works unchanged (`file(row.reads_1)`).
- **The input form is a flag.** `InputForm` is checked in about fifteen places across six
  packages:
  - comeni-core: materialise, validation;
  - compiler: emit (4), gates (2), readme (2);
  - Mendel: bindings (2), bundle;
  - Wiener: artifacts, routes.

  This is the type-code smell: every new behaviour would add an `if` in each place.

## Goals

- Every cloud file reaches Nextflow on this machine or a cluster as a **signed, read-only link
  to that one object, expiring**. The keys never leave Wiener.
- New pipelines always read samples from a **sample sheet**, so samples are links too.
- The input form becomes **polymorphic**: one class per form, chosen from a table, like
  `runners.KINDS`. No caller branches on the enum.
- References may be cloud files.

## Non-goals

- Changing AWS Batch or Azure Batch. They already read `s3://` or `az://` natively with their
  own keys, and keep doing so.
- Changing saved pipelines. A saved `DIRECT` pipeline still emits byte for byte as before and
  runs as saved.
- Refactoring the rest of `emit.py`. Only the input-form code moves out of it.

## Anti-goals

- Keys copied to a cluster or written into a run's folder.
- A saved pipeline silently re-resolved or re-emitted differently.
- A new `if input_form` anywhere.

## Approaches considered

| | What | Cost | Verdict |
|---|---|---|---|
| A | Send the source's keys to the cluster for a run, loaded and deleted before Nextflow starts | Medium | Rejected: keys on a shared machine; leaves the one-key-per-cloud limit and the "named S1_R1, alone in the folder" rule |
| B | Signed links for named files; staged samples keep keys, never to a cluster | Medium | Interim: the key path becomes permanent |
| **C** | **B, plus every new pipeline reads samples from a sample sheet, so samples are links too; the input form made polymorphic** | ~2× B | **Recommended**: one way to read cloud data everywhere; the key path is only for saved `DIRECT` pipelines |

## Design

### 1. The input form as a strategy (compiler, Mendel, Wiener)

The enum stays on the artifact. `pipeline.yml`'s `input_form` keeps its values, so there is no
schema bump. Each package that acts on the form gets one small abstract class and one
implementation per form, looked up from a table. comeni-core cannot know Groovy, and Wiener must
not import Mendel, so each package owns its own part:

- **`mendel_compiler/inputs.py`**: `SampleInput` (ABC) with `DirectInput` and `SheetInput`.
  Registered in `FORMS: dict[InputForm, SampleInput]`. Its methods are:
  - `channels(pipeline)`: the channel lines, moved from `emit._from_samplesheet` and the direct
    branch;
  - `entry_params(pipeline)`;
  - `test_param(name, pipeline)` and `stub_param(name, pipeline)`: the profile lines;
  - `gate_fixtures(workdir, pipeline)`: from `gates.py`;
  - `bundle_files(pipeline)`: the test sample sheet in a zip;
  - `readme_inputs(pipeline)` and `readme_test_note(pipeline)`.

  `emit`, `gates`, `readme` and Mendel's `bundle` call `FORMS[pipeline.input_form]`.
- **`mendel_api/services/data/bindings.py`**: a `SampleBinding` with `StagedBinding` (`DIRECT`:
  `{"stage": …}`) and `RowBinding` (`SAMPLESHEET`: rows and header). The two branches move into
  these two classes.
- **comeni-core `materialise._form`**: chooses `SAMPLESHEET` for every pipeline with a
  per-sample input. It is the only place a new pipeline's form is decided. `DIRECT` remains a
  form a saved file can name.
- **Wiener** reads `input_form` only to describe the run sheet's table (`artifacts`, `routes`).
  That is data, not behaviour; it stays as is.

A future form, such as a table from a LIMS export, is one class and one table entry.

### 2. How a place reads a cloud object (Wiener)

- **`DataSource.signed_link(uri, ttl) -> str`**:
  - `S3Source` presigns a GET with boto3;
  - `AzureSource` makes a read-only blob SAS;
  - `MemoryStore` gives a test URL.

  The source holds the keys, so only it can sign.
- **`Runner.cloud_input(source, uri) -> str`**: what Nextflow is given for one cloud object at
  this place.
  - The base implementation returns `source.signed_link(uri, LINK_TTL)`. `LocalRunner` and
    `SshRunner` inherit it.
  - `AwsBatchRunner` and `AzureBatchRunner` override it to return the `s3://` or `az://` URI
    when they can read it natively. This replaces today's `reads_source` decision for named
    files.
- `stage()` maps every cloud value, whether a single file or a sample sheet cell, through
  `cloud_input`.
- `source_environment` remains only for a saved `DIRECT` pipeline's cloud pattern on this
  machine: one source, by construction.
- `SshRunner` refuses that case at submit (`MW0106`, with the reason "this saved pipeline
  reads samples by a pattern, which needs keys; rebuild it").
- `LocalRunner.cannot_read`'s one-set-per-cloud check now applies only to that case.
- **`LINK_TTL`** is 7 days, the most S3 allows for key-signed links. The run page says a run
  that reaches a file later fails on it. Wiener signs at launch, not at submit, so a queued run
  does not lose time.
- Links are never logged by Comeni, and never stored outside the run's folder.

### 3. References from the cloud (Mendel)

- `references.choose` (the agent) and `routes/data._measured_reference` (by hand) read the
  file through `files.file_of(uri, roots)`, so local and cloud are one path. Local reading is
  unchanged.
- The by-hand route is Mendel's API, which never calls Wiener. A cloud reference added there is
  recorded and measured by the rescan job it already starts, in the worker.
- Standard reference downloads stay local.

### 4. Words

- "Read in place" becomes accurate. On AWS Batch and Azure Batch, steps read the bucket. On
  this machine and a cluster, Nextflow **downloads each cloud file into the run's work folder**,
  deleted with the run.
- The how-tos lose the three limits and say this instead.

## Reproducibility and the saved pipeline

- A new build of a one-input analysis now emits a sample-sheet pipeline, so its digests differ
  from a build of the same analysis before this change. `pipeline_file.differences` already
  reports that when a saved file is rebuilt.
- A saved file is never re-emitted on publication.
- A golden test pins `DirectInput`'s output byte for byte against today's, so old files keep
  emitting the same Nextflow.

## Tests

- **Strategy:**
  - each `SampleInput` and `SampleBinding` method on both forms;
  - a guard that no module outside `inputs.py` and `bindings.py` compares `input_form`. Its
    failure is recorded in the guard ledger.
- **Goldens:**
  - `DIRECT` unchanged;
  - the one-input pipelines re-blessed as sample sheets;
  - the stub fixtures (`test_fan_out.py` two pairs) through a sheet.
- **Links:**
  - `signed_link` on moto and Azurite: the link reads the object, and expires;
  - `cloud_input` per runner;
  - a guard that no key value reaches the run's folder or the session files.
- **Cluster:** a cloud sample sheet run on `SshRunner` carries links, sends no keys, and
  `rsync`s nothing for them; a saved `DIRECT` cloud run is refused.
- **References:** choose and add a cloud reference through a stand-in Wiener client.
- **`make verify`**, because emission changes, and the Nextflow stub and preview gates.

## Left to the builder

- The exact class and method names above.
- Whether `gate_fixtures` returns files or writes them.
- The wording on the run page.
