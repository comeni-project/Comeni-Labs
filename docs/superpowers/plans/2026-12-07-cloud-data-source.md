# Plan: cloud storage as a data source (#516)

Spec: [2026-12-07-cloud-data-source-design.md](../specs/2026-12-07-cloud-data-source-design.md).
Branch `feat/516-cloud-data`, stacked on #644. Estimate: a day and a half.

- [x] 1. Wiener: `ObjectStore.list` and `head` on Memory, S3 and Azure; contract tests on moto and
      Azurite.
- [ ] 2. Wiener: `DataSource` (S3, Azure), `SOURCE_KINDS`, `running.sources`, routes (list
      sources, browse a folder, read a head capped at 4 MB, check), `paths_outside` accepting
      owned URIs, `Runner.reads_source` and `source_environment`, a submit refused with `MW0106`,
      sources' keys only in Nextflow's environment (guard), and the copies preview counting
      cloud files as read in place.
- [ ] 3. Mendel: the scan on `DataFile` (`LocalFile`, `CloudFile`), with no change for local
      folders; a Wiener client for the worker; ticking a cloud URI.
- [ ] 4. Frontend: Cloud storage on the Data rail (browse, tick); a Cloud data editor in Settings;
      the run menu's reason for a place that cannot read a source.
- [ ] 5. Docs (how-to), CHANGELOG, targeted tests, browser walk, full `make check`, PR.
