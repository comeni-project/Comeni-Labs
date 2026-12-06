# Plan: remote runners, AWS Batch first (#618, #519)

Spec: [2026-12-06-remote-runners-design.md](../specs/2026-12-06-remote-runners-design.md).
Branch `feat/618-aws-batch`, stacked on #514's branch. Estimate: two to three days. Each step
lands as its own commit.

- [x] 1. **The shared codec.** `FernetCodec` and `codec_from_env` move from
      `mendel_api.services.settings_codec` to `comeni_core.settings.codec`, beside the
      `SecretCodec` protocol, and Mendel's module re-exports them. `comeni-core` gains
      `cryptography`. Wiener's `installation()` gets the codec. Existing codec tests move with it.
- [ ] 2. **`Runner` and `LocalRunner`**, as a refactor with no behaviour change:
      `wiener_api/runners/` with `base.py` (`Runner` ABC, `Problem`) and `local.py`. The launcher
      keeps claiming, copying, weblog, `--outdir`, pty and pid, and asks the runner for the profile,
      work URI, site facts (the resource limits move to `LocalRunner`), environment and staging
      (`_stage` and `_materialise_tables` behind `place_file` / `place_sample` hooks). Every
      existing launcher test passes unchanged.
- [ ] 3. **`ObjectStore`, `MemoryStore` and `S3Store`**: one contract test suite runs against
      both, with MinIO in a container (skipped without Docker locally; a CI service). `boto3`
      is a direct dependency of `wiener-api`.
- [ ] 4. **`BatchRunner` and `AwsBatchRunner`, `AwsBatchConfig`**: staging uploads and rewrites
      (sample folders, samplesheet cells, path params), `site_config` with no secrets, credentials
      only in `environment()`, `clean`, and `check`. Tests use a `MemoryStore`. A guard fails if a
      secret appears in the run's folder.
- [ ] 5. **The factory and settings**: `running.runners` collection (AWS fields, a sealed
      secret) and `runners.of(installation)`. A run records `runner` (migration); the run API
      takes a configured runner's name (`MW0104` otherwise); the launcher builds the run's runner;
      retention and deletion call `clean`; the terminal refuses a remote run (`MW0103`).
- [ ] 6. **Frontend**: the run sheet's *Where it runs* picker, the copy notice listing the files
      and size before launch (D1, D7), and the runner shown on the run page.
- [ ] 7. **Docs and CI**: a how-to for setting up AWS Batch (resources, an IAM policy to copy,
      the AMI's CLI); MinIO as a CI service pinned by digest; CHANGELOG. Targeted tests and the
      full `make check`.
- [ ] 8. **Manual AWS walk**: by the operator, with a real account. The how-to says what to check.
