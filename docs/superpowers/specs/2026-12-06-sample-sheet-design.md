# A sample sheet joins as columns (#515)

Status: design calls are mine, under the operator's go-ahead for 0.0.2 (2026-12-06). Milestone 0.0.2.

## Problem

A lab already has its conditions and batches in a spreadsheet. Today each value is typed into
the Samples table with *+ Add column*, one cell at a time.

## What exists

- `analysis_data.columns`: `{column: {sample: value}}`. These are set by `PUT /data/{id}/columns`
  (a column) and `PUT /data/{id}/columns/{name}/{sample}` (a cell). A column named after a fact the
  data measured is refused (`MI0225`).
- `_change` in `routes/data.py` saves one change and rebuilds the pipeline once.
- The run's samplesheet reads these columns (`services/data/bindings.py`).

## Design

**A pure joiner**, `mendel_api/services/data/sheet.py: join(text, samples, measured, columns)`,
returns the new columns and a report:

- **Format.** CSV or TSV, chosen by the header line: a tab means TSV. It is read with the `csv`
  module. A first row is required, and it is the header. A leading BOM is dropped. The text is
  capped at 1 MiB, which is far above a lab's sheet.
- **Which column names the sample**: the first header that is `sample`, `sample_id`,
  `sample_name`, `name` or `id`, ignoring case and spaces. If none matches, the first column.
  The report says which column it used.
- **Matching**: exact, then ignoring case, against the analysis's sample names. A sheet name
  matching two samples by case alone is not joined and is reported as ambiguous.
- **Columns joined**: every other non-empty header, trimmed. Skipped and reported:
  - a header naming a measured fact;
  - a repeated header (the first one is used);
  - a column with no value for any matched sample.

  A column that exists is merged: matched samples take the sheet's value, and others keep theirs.
- **Report**: `sample_column`, `matched` (count), `unmatched` (sheet names that match no sample,
  sorted), `missing` (samples with no row, sorted), `joined` (column names) and `skipped`
  (name and reason).

**A route**, `POST /data/{id}/sheet` with `{text}`, applies the result in one `_change`, so there
is one rebuild. It answers `{data, report}`. A sheet that matches no sample changes nothing and
answers 422 with `MI0229`, saying which column it read the names from.

**Frontend.** An *Add a sample sheet* button sits beside *+ Add column* on the first samples
table, using a hidden file input (`.csv`, `.tsv`, `.txt`). A file can also be dropped anywhere
on Samples. A report panel above the tables reads, for example: *Joined condition and batch for
22 of 24 samples, matched by `sample`. 2 samples have no row: S23, S24. 1 row matches no sample:
S99.* It lists skipped columns with their reasons and can be dismissed.

## Not in scope

Typed columns (numbers, levels), a template download, or keeping the original sheet file. The
values are stored like typed cells, so they can be edited one by one afterwards.

## Tests

- Pure (`join`): CSV and TSV; the sample column by name and by position; matching that ignores
  case; an ambiguous match; a measured header skipped; a duplicate header; merging into an
  existing column; a BOM; unmatched and missing rows reported; the size cap.
- Database: the route joins and rebuilds once; a sheet that matches nothing is refused with
  `MI0229`.
- Frontend: the button posts the text and shows the report; dropping a file does the same.
  Then a browser check at desktop and phone widths.
