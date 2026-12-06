# Plan: a sample sheet joins as columns (#515)

Spec: [2026-12-06-sample-sheet-design.md](../specs/2026-12-06-sample-sheet-design.md).
Branch `feat/515-sample-sheet`, which is stacked on `feat/521-open-pipeline-file`. Estimate: half a day.

- [x] 1. Pure `services/data/sheet.py: join`, written test first: CSV and TSV, the name column,
      matching that ignores case, ambiguous names, skipped columns, merging, BOM, the size cap,
      and none matched.
- [x] 2. `MI0229` declared. `POST /data/{id}/sheet` applies the join in one `_change`. Database
      tests: one rebuild; a sheet that matches nothing is refused and changes nothing.
- [x] 3. `make client`. The `joinSheet` hook, the *Add a sample sheet* button, a drop zone on
      Samples, and the report panel. Vitest for the button, the drop and the report.
- [x] 4. Browser check at desktop and phone widths. Docs (add-your-data) and CHANGELOG.
- [ ] 5. Targeted tests, then `make check` once at the end of the 0.0.2 sweep.

## Deviations

- The report's model is `SheetReport`, not `Report`: the generated client names schemas by
  class.
- Fixed on the way (operator's fix-don't-file rule): below `lg`, the Data pages' grid had no
  column template, so the samples table widened the page on a phone and hid the table's actions.
  This was measured the same on `main` (a 1350 px panel in a 390 px viewport); it is 296 px now.
- The invariant 15 UI guard (`norule.test.ts`) refused the sheet's file input. With the
  operator's approval (2026-12-06), the guard was narrowed: a browser never gives a page a chosen
  file's path, so a file input is no longer an offence, but a control asking for a path still
  is. It was shown failing against a planted path placeholder (guard ledger). The invariant and its
  backend guard are unchanged.
