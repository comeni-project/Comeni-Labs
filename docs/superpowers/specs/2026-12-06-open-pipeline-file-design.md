# Open a pipeline file (#521)

Status: approved choices (operator, 2026-12-06): keep the saved file and its decisions; keep the
original authors. Milestone 0.0.2.

## Problem

Welcome and Home cannot start an analysis from a saved `pipeline.yml`. `POST /pipeline/drafts`
takes a graph, and nothing turns a kept file back into an analysis.

## What exists

- `Pipeline.goal` (`comeni_core/artifact/pipeline.py`) projects the file's `intent` and `facts`
  into a `Goal`. Its constraints carry `by` and `because` on parameter overrides and producer
  pins, which are the tier-4 answers and who gave them.
- `Decisions.from_goal` (`mendel_authoring/decisions.py`) and `decisions.import_goal`
  (`mendel_api/services/decisions.py`) turn a goal into decision rows. Nothing calls
  `import_goal`, and it stamps every parameter as the importer's, dropping `by` and `because`.
- In the builder, decision rows are the source of truth, and the canvas is projected from a
  build over them (`agent/build.py: resolve`). `drafts.keep` writes `pipeline.yml`
  under the server-chosen draft root and stages module sources beside it. The bundle and the
  run use that directory.
- `staging.stage` copies the module source the *current* registry holds and does not compare
  digests. So a saved file can be kept byte for byte only when this machine resolves it to the
  same pinned contracts.

## Design

`POST /api/pipeline/drafts/import` takes the file's text as the request body. The server never
takes a path (invariant 15). The size is capped at 2 MiB, which is far above any real pipeline
file.

1. **Parse strictly**: `Pipeline.model_validate(yaml_strict.loads(text))`. A model-level
   refusal (`MD0207`, `MD0211`, ...) answers 422 with its code. A starter (only `intent` and
   `facts`) is accepted too; it simply has nothing to compare.
2. **Create a draft** named after the file (unless it is the generic `pipeline.yml`), or else
   what it makes, as the vocabulary names it.
3. **Import the decisions with their authors.** `import_goal` gains `keep_authors=True`: a
   parameter or producer whose constraint says `by: model` is written with
   `actor_kind=MODEL` and its `because`. Every other choice is written as `PERSON`. Each row's
   action is `import`, so history shows it came from a file. Model choices stay tier 4 and
   flagged.
4. **Build once** from the imported decisions with today's registry, the same way the builder
   does, so the canvas exists.
5. **Compare** the build with the saved file: for each step, the id, contract id and contract
   digest, and every setting's value; plus the channel names. Order is ignored, and the
   collections are sorted.
   - **Same:** the uploaded text is written verbatim as the draft's kept `pipeline.yml`. Its
     modules are staged, which is now safe because the digests match. The draft is recorded as
     kept with the build's fingerprint, so it reads *kept, unchanged* and can be bundled and
     run exactly as saved. The person's first change rebuilds, the same as for any kept
     pipeline.
   - **Different:** nothing is kept. The analysis opens on today's build, and the response
     lists each difference in plain words (for example, *step `align`: contract digest
     changed*, or *`trim.min_len`: 20 in the file, 25 now*). The person reviews it and keeps it
     anew. Running a file whose pinned modules this machine does not hold would not be running
     the saved file.
6. **Open its conversation**, the same as `openDraftSession`, and answer
   `{draft_id, session_id, kept: bool, differences: [str]}`.

### Frontend

- An **Open a pipeline file** link beside *Start from a folder of data* on Welcome, and the
  same action on Home. It uses a hidden `<input type=file accept=".yml,.yaml">` and posts the
  text.
- On success it opens `/build?session=<id>`. If there are differences, the builder shows them
  once, as a notice the person dismisses, saying the file was rebuilt with today's tools and
  listing what moved.
- A refusal shows the coded message in place.

## Not in scope

- Re-importing into an existing analysis, or merging two files.
- Fetching modules at a file's pinned digests from elsewhere (the registry's job; see #524).
- Keeping the differences after the first notice. The draft's *changed since kept* flag and
  the builder's own diff cover the rest.

## Tests

- Pure: author mapping for `Decisions` import (model with because, person, absent).
- Pure: comparison of a saved pipeline with a rebuilt one (same; digest moved; value moved).
- Database (`make test`): importing a pipeline the example build kept gives `kept: true`, the
  same artifact text, and model rows with their because. Importing a file with a changed setting
  gives `kept: false` and names the setting. An invalid or oversized body is refused.
- Frontend: the Welcome link posts the file and navigates; a refusal shows the message. Then a
  browser check on Welcome and Home.
