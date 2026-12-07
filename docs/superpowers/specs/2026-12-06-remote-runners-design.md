# Remote runners: AWS Batch first, with staged inputs (#618, #519)

Status: design under the decided [safety audit](2026-12-06-data-leaves-the-machine-audit.md)
(D1 to D7; AWS Batch first; results always come home). Milestone 0.0.2. The operator asked for a
clean object model, so that Azure and SSH are each one more pair of classes, not more branches.

## Problem

Wiener launches only `local` (`routes/runs.py`: `executor: Literal["local"]`).
`services/launcher.py` is a module of functions with "this machine" assumed throughout: a work
directory on the local disk, inputs symlinked into it (`_stage`), results in the run's folder,
and a pid to cancel. Nothing in it can be swapped for another place to run.

## The object model

Two interfaces, each with one implementation per place, and one factory that reads the
installation's settings. Nothing else in Wiener branches on a provider's name.

```
                ┌──────────────────────── Runner (ABC) ────────────────────────┐
                │ name, label                                                  │
                │ profile() -> str            # Nextflow executor profile      │
                │ work_uri(run) -> str        # -w                             │
                │ site_config(run) -> str     # executor facts, never secrets  │
                │ environment() -> dict       # credentials, process env only  │
                │ stage(run, params) -> dict  # inputs where the tasks read    │
                │ clean(run) -> None          # delete remote copies (D5)      │
                │ check() -> list[Problem]    # Settings → Check               │
                └──────────────────────────────────────────────────────────────┘
                     ▲                         ▲                    ▲
               LocalRunner              BatchRunner (ABC)        SshRunner (later)
           (today's behaviour)          uses an ObjectStore
                                          ▲            ▲
                                  AwsBatchRunner   AzureBatchRunner (later)

        ObjectStore (ABC): uri(key), put(path, key), delete(prefix), exists(key), check()
             ▲                     ▲
          S3Store            AzureBlobStore (later)
```

- **`Runner`** is the strategy for *where* a run executes. `launcher.launch` asks the run's
  runner for each place-specific fact and keeps everything that is the same everywhere: claiming
  the run, copying the artifact, the weblog block, `--outdir`, the pseudo-terminal and the pid.
- **`LocalRunner`** is today's code, moved and unchanged: `_stage` symlinks, the work directory
  under `work_root`, and nothing to clean. Every existing launcher test runs against it.
- **`BatchRunner`** is the shared template for cloud batch services. It stages inputs through its
  `ObjectStore` and cleans them up, and leaves the executor and credentials to its subclass. AWS
  and Azure differ only in config lines and credential names.
- **`ObjectStore`** is the only class that talks to a cloud storage API. `S3Store` wraps boto3
  and is the one place a bucket name and a key are joined.
- **`RunnerConfig`** (frozen pydantic, one subclass per runner) is what Settings stores.
  `AwsBatchConfig`: `region`, `queue`, `bucket`, `prefix`, `cli_path`, and the credentials (an
  access key id and a secret, sealed). Configs validate on their own, so a runner never receives a
  half-filled one.
- **`runners.of(installation) -> dict[str, Runner]`** is the factory, the one place a config
  becomes a runner. The run sheet lists what it returns, and a run stores its runner's `name`.

Head placement (audit D2): for both runners **Nextflow's head runs here**, so events reach the
local ingest app as they do now. Only the task containers run in AWS.

## AWS Batch, concretely

- **Profile** `awsbatch` (already emitted), with `-w s3://<bucket>/<prefix>/runs/<run>/work`.
- **`site_config`**: `aws.region`, `process.queue`, `aws.batch.cliPath`, and nothing secret. The
  weblog and trace blocks stay the launcher's.
- **`environment()`**: `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` for the Nextflow process
  only, opened from the sealed setting by Wiener's worker at launch. They are never written to
  `site.config`, `params.json`, `console.log` or a table (audit D3).
- **`stage` (#519)**: after `paths_outside` has checked every path against the data roots, each
  local input file is uploaded to `s3://…/runs/<run>/inputs/<param>/<name>`, and the parameter is
  rewritten to those URIs (samplesheet cells too). Only the files the run's parameters name are
  uploaded, never their folders (D1). The run sheet lists them first: *These 24 files (3.1 GB)
  will be copied to s3://lab-bucket/comeni/ for this run.*
- **Results come home (D5)**: `--outdir` stays the run's local `results/` folder. Nextflow's head
  publishes from S3 to it, as it does for any work directory.
- **`clean`**: when the run's work is deleted under the retention settings, or with the run,
  `s3://…/runs/<run>/` (work and inputs) is deleted too.
- **`check`**: the store can put, read and delete one object under the prefix, and Batch can
  describe the queue. This drives Settings → *Check*.
- **Cancel** is unchanged: signalling the local head makes Nextflow cancel its Batch jobs.
- **No console shell** on a Batch run (D6). The terminal refuses it with `MW0103`; the Console
  still shows Nextflow's output.

**Before the first run** (documented, not automated): an S3 bucket, a Batch compute environment
and job queue, an instance role that can read and write the bucket, an AMI with the AWS CLI at
`cli_path`, and an IAM user whose policy is limited to that bucket prefix and that queue. The how-to
gives the policy to copy.

**Routes** sit under Wiener's existing `/api/wiener` prefix (`/api/wiener/runners`, `…/check`,
`…/copies`), so nginx and Vite route them to Wiener with no new rule.

## Settings and storage of secrets

- `running.runners`, a collection setting in Wiener's *Running* section. Each item is a named
  runner config, and the AWS secret is a sealed field (Fernet, `COMENI_SETTINGS_KEY`, as Mendel
  seals model keys). The old `running.executor` choice is removed: each run picks its place on the
  run sheet (Run on ▾), remembered per analysis.
- A run records `runner` (its name) and keeps `executor` for its profile. The run API accepts
  any configured runner's name, replacing `Literal["local"]`, and answers 422 (`MW0104`) for
  an unknown one.

## Testing without an AWS account

- `ObjectStore` contract tests run one suite against `MemoryStore` and against `S3Store` on
  **moto**, which serves the S3 API in-process. The S3 code runs its real boto3 calls in CI with
  no container and no account. MinIO was the first plan, but its images are no longer pullable
  without a login (2026-12-06).
- `AwsBatchRunner` is tested with a `FakeStore`: the config lines, the work URI, the environment
  (it holds the key, and `site.config` never does), staging rewrites, and cleaning.
- `LocalRunner` keeps every existing launcher test.
- A guard fails if any secret value appears in `site.config`, `params.json` or the run's folder.
- **A real AWS run is a manual walk** by the operator, recorded as evidence. It is not in CI.

## Not in scope here

Azure Batch and SSH, which come next as `AzureBatchRunner` with `AzureBlobStore`, and
`SshRunner`. Reading data from S3 as a source (#516). Fusion/Wave, which would send metadata to
a third party.
