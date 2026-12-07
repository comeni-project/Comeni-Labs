# Plan: standard references (#514)

Spec: [2026-12-06-standard-references-design.md](../specs/2026-12-06-standard-references-design.md).
Branch `feat/514-standard-references`, stacked on #515's branch (References.tsx). Estimate: a day.

- [x] 1. Core: `StandardFile` and `TypeDeclaration.standard`, and `Vocabulary.standards` grouped
      by set, with label agreement checked. Pure tests first.
- [x] 2. Settings: the `references.download` toggle; `MENDEL_REFERENCE_ROOT`; diagnostics
      `MI0230` and `MI0231`.
- [x] 3. `services/data/standard.py`: set state from disk, and the download job (stream, size
      cap, sha256, gunzip, manifest, failed.json, disk check, progress), with
      `httpx.MockTransport` tests.
- [x] 4. Routes (list, download, use) and the worker function. Database tests.
- [x] 5. Compose: the reference root mounted read-write in the Mendel worker, read-only
      elsewhere, and added to both data-root lists. `.env.example`.
- [x] 6. `make client`. The Standard references panel. Vitest.
- [x] 7. Registry PR: the `standard:` entries with streamed checksums, and `ENGINE_REF` pinned to
      this branch's commit.
- [ ] 8. Browser check, downloading the yeast set for real through a test catalogue entry. Docs
      and CHANGELOG. Targeted tests and the full `make check`.

## Deviations

- The setting's key is `registry.reference_downloads`, in the *Registry* place of Settings, not
  `references.download`: a catalogue section is one place on the page.
- Progress is a `progress.json` the worker writes beside the set, not Redis: the folder is the
  only state, and a file not touched for two minutes reads as a stopped download.
- The panel keeps following a set it asked for until it reads ready or failed. The worker starts
  a moment after the request, and the first refetch otherwise read *absent* and stopped (browser
  walk, 2026-12-06).
- Fixed on the way: the reference folder appeared in the folder tree as a folder to tick. It is a
  data root for path checks only (`settings.person_roots`), with a guard shown failing without it.
- Fixed on the way: production's volume overrides gave the API and Mendel's worker no data folder.
- Walked for real: the yeast set downloaded, verified (1.4 s), used, and *In use* at 1440 and
  390 px, against a throwaway API, worker and Redis.
