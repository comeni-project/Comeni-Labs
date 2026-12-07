# Plan: cloud storage as a data source (#516)

Spec: [2026-12-07-cloud-data-source-design.md](../specs/2026-12-07-cloud-data-source-design.md).
Branch `feat/516-cloud-data`, stacked on #644. Estimate: a day and a half.

- [x] 1. Wiener: `ObjectStore.list` and `head` on Memory, S3 and Azure; contract tests on moto and
      Azurite.
- [x] 2. Wiener: `DataSource` (S3, Azure), `SOURCE_KINDS`, `running.sources`, routes (list
      sources, browse a folder, read a head capped at 4 MB, check), `paths_outside` accepting
      owned URIs, `Runner.reads_source` and `source_environment`, a submit refused with `MW0106`,
      sources' keys only in Nextflow's environment (guard), and the copies preview counting
      cloud files as read in place.
- [x] 3. Mendel: the scan on `DataFile` (`LocalFile`, `CloudFile`), with no change for local
      folders; a Wiener client for the worker; ticking a cloud URI.
- [x] 4. Frontend: Cloud storage on the Data rail (browse, tick); a Cloud data editor in Settings;
      the run menu's reason for a place that cannot read a source.
- [x] 5. Docs (how-to), CHANGELOG, targeted tests, browser walk, full `make check`, PR.

## Deviations

- Staged samples are not refused outright: when a cloud folder's files are already named as
  staging would name them, and nothing else there matches, the run reads them in place by that
  pattern (`sources.in_place_pattern`). The browser walk found the example pipeline stages its
  reads, so refusing would have made cloud data unusable with it. `MW0108` is the case where
  they can't be.
- The diagnostics are `MW0106` (a place that can't read the data) and `MW0108` (staged samples
  that can't be read in place). Two sources with different keys on this machine also answer
  `MW0106`, naming why.
- Walked in a browser (2026-12-07) with an Azure source in Azurite, served by a walk-only wrapper
  that points the Azure store at the emulator: a source saved and checked, browsed and ticked on
  Data, three samples scanned through Wiener (C01–C03, paired, 150 bp), and the menu greying out
  AWS Batch and SSH with their reasons.
