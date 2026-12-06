# Plan: open a pipeline file (#521)

Spec: [2026-12-06-open-pipeline-file-design.md](../specs/2026-12-06-open-pipeline-file-design.md).
Branch `feat/521-open-pipeline-file`. Estimate: half a day.

- [x] 1. `decisions.import_goal(..., keep_authors=False)`: when true, parameter and producer rows
      take `actor_kind` and `because` from the goal's `by`/`because`. Test first (database): an
      imported model pin reads back `by: model` with its because; the default still stamps the
      importer.
- [x] 2. `mendel_compiler.pipeline_file.differences(saved, rebuilt) -> list[str]`: pure, sorted;
      steps by id (contract id, digest, setting values) and channel names. Pure tests: same,
      digest moved, value moved, step added and removed.
- [x] 3. `services/drafts.import_file(text, who) -> Imported`: parse strictly, create, import
      with authors, build once, compare, and write the text verbatim and stage modules when they
      are the same. The route is `POST /pipeline/drafts/import` (text body, 2 MiB cap, 422 with
      code), and it opens the session. Database tests: the round trip of a kept example gives
      `kept`, the same text and bundles; a changed setting gives differences; an oversized or
      invalid file is refused.
- [x] 4. `make client`. On Welcome and Home, an *Open a pipeline file* action (hidden file
      input, post, navigate). In the builder, a one-time differences notice. Vitest for the
      action.
- [x] 5. Browser check on Welcome, Home and the builder (desktop and phone width). Docs: the
      user how-to that covers starting an analysis gains the file route. CHANGELOG.
- [ ] 6. Targeted tests, then `make check` once; a single commit referencing #521.

## Deviations

- The analysis is named after the uploaded file (unless it is the generic `pipeline.yml`), or
  else after what it makes, as the vocabulary names it (`Gene counts matrix`). Naming it after
  the bare type id read poorly on Home.
- A file whose decisions do not build here is still opened, with one difference that says why.
- The full `make check` runs once at the end of the 0.0.2 sweep (operator's batching rule),
  not per issue. Targeted suites passed: the pipelines, authoring, infrastructure and compiler
  suites (533 passed).
- Step 3 landed as `services/imported.py: open_file`, not in `drafts.py`, which is already long.
