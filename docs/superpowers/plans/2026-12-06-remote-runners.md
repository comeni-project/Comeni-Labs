# Plan: remote runners, AWS Batch first (#618, #519)

Spec: [2026-12-06-remote-runners-design.md](../specs/2026-12-06-remote-runners-design.md).
Branch `feat/618-aws-batch`, stacked on #514's branch. Estimate: two to three days. Each step
lands as its own commit.

- [x] 1. **The shared codec.** `FernetCodec` and `codec_from_env` move from
      `mendel_api.services.settings_codec` to `comeni_core.settings.codec`, beside the
      `SecretCodec` protocol, and Mendel's module re-exports them. `comeni-core` gains
      `cryptography`. Wiener's `installation()` gets the codec. Existing codec tests move with it.
- [x] 2. **`Runner` and `LocalRunner`**, as a refactor with no behaviour change:
      `wiener_api/runners/` with `base.py` (`Runner` ABC, `Problem`) and `local.py`. The launcher
      keeps claiming, copying, weblog, `--outdir`, pty and pid, and asks the runner for the profile,
      work URI, site facts (the resource limits move to `LocalRunner`), environment and staging
      (`_stage` and `_materialise_tables` behind `place_file` / `place_sample` hooks). Every
      existing launcher test passes unchanged.
- [x] 3. **`ObjectStore`, `MemoryStore` and `S3Store`**: one contract test suite runs against
      both, S3 on moto in-process (deviation: MinIO's images need a login now). `boto3` is a
      direct dependency of `wiener-api`; `moto[s3]` a dev one.
- [x] 4. **`BatchRunner` and `AwsBatchRunner`, `AwsBatchConfig`**: staging uploads and rewrites
      (sample folders, samplesheet cells, path params), `site_config` with no secrets, credentials
      only in `environment()`, `clean`, and `check`. Tests use a `MemoryStore`. A guard fails if a
      secret appears in the run's folder.
- [x] 5. **The factory and settings**: `running.runners` collection (AWS fields, a sealed
      secret) and `runners.of(installation)`. A run records `runner` (migration); the run API
      takes a configured runner's name (`MW0104` otherwise); the launcher builds the run's runner;
      retention and deletion call `clean`; the terminal refuses a remote run (`MW0103`).
- [x] 6. **Frontend**: the run sheet's *Where it runs* picker, the copy notice listing the files
      and size before launch (D1, D7), and the runner shown on the run page.
- [x] 7. **Docs and CI**: a how-to for setting up AWS Batch (resources, an IAM policy to copy,
      the AMI's CLI); CHANGELOG. Targeted tests and the
      full `make check`.
- [ ] 8. **Manual AWS walk**: by the operator, with a real account. The how-to says what to check.

## Deviations

- S3 is tested on moto in-process, not MinIO in a container: MinIO's images need a login now.
  CI needs no new service.
- The routes are `/api/wiener/runners…`, under Wiener's existing prefix, so nginx and Vite route
  them with no new rule.
- The diagnostics are `MW0104` (unknown runner) and `MW0105` (no shell beside a remote run):
  `MW0103` was taken.
- Cleaning a run's remote copies happens after its transaction commits, so no storage call holds
  a row lock or the retention sweep's transaction.
- The run sheet's copy notice is inline whenever a remote runner is chosen, rather than a
  one-time dialog. Choosing the runner is the choice; the notice says what it means.
- Walked in a browser (2026-12-07) against a throwaway Mendel, Wiener and Redis: a runner saved
  through Wiener's settings route (its secret Fernet-sealed in `wiener_setting`), the run sheet at
  1440 and 390 px saying *14 files (26 MB) will be copied to s3://lab-bucket/comeni/*, and a
  submit stored as `lab-aws` / `awsbatch`. Not launched: there was no AWS account.

## Azure Batch (2026-12-07)

- [x] `AzureBlobStore` (contract suite on Azurite, a CI service pinned by digest) and
      `AzureBatchRunner` / `AzureBatchConfig`, registered in `KINDS`. Azure fields added to
      `running.runners`.
- [x] `Runner.profile` may be `None`: the emitted profiles are a fixed set inside every kept
      pipeline's digests, so Azure names `process.executor = 'azurebatch'` in `site.config` and
      the run passes only the container profile.
- [x] How-to `run-on-azure-batch.md`; guard shown failing with a key planted in `site.config`.
- [ ] Manual Azure walk by the operator, with a real subscription.

## SSH (2026-12-07)

Spec: [2026-12-07-ssh-runner-design.md](../specs/2026-12-07-ssh-runner-design.md).

- [x] `Runner.wrap` and `Runner.ingest_url` hooks (defaults unchanged); the launcher uses them.
- [x] `SshConfig` / `SshRunner`: read in place under the shared folder, `rsync` the rest; sample
      links point at remote paths; the samplesheet and argv are named as the cluster sees them;
      schedulers `slurm`, `pbspro`, `lsf`, `sge` and `local`.
- [x] `ssh_session`: a per-run agent fed by stdin, mirror up, `ssh -tt -R` with
      `ExitOnForwardFailure`, results home, and the agent always stopped. Tested against
      stand-in binaries; guard shown failing with the key planted in `ssh-session.json`.
- [x] How-to `run-on-a-cluster.md`.
- [ ] Manual cluster walk by the operator.

## Runner UI (2026-12-07)

Designs: the *Comeni runners UI* board, option C ("Run on ▾"), chosen by the operator.

- [x] `Runner.reads_in_place` and `summary` per class; the copies preview splits read in place
      from copied; `runner_check` remembers each runner's last check; `POST /runners/check`
      checks an unsaved record.
- [x] Settings → Running → **Places to run** (`preferences/Runners.tsx`): only the chosen kind's
      fields, a hidden multi-line key, check before saving, last check per runner, unusable
      runners with why, two-step remove. The obsolete `running.executor` setting is removed.
- [x] Run sheet: **Run on … ▾** (`RunOn.tsx`) with each place's data handling and check, the
      choice remembered per analysis, and a **What happens** panel. The radio list (`Where.tsx`)
      is gone.
- [x] The run page names where a run ran (header chip, rail); the Console offers no shell beside
      a remote run; the Now panel names the place.
- [x] Browser walk at 1440 and 390 px against a throwaway Mendel, Wiener and Redis. It found and
      fixed: the obsolete setting above the editor, the phone menu under the rail, a queued run
      saying "Running on", the Now panel saying "this machine", and a missing separator in the
      menu.
