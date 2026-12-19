# comeni-report

`comeni-report` turns a saved `pipeline.yml`, and a run when there is one, into one report page
for a reader who is not in informatics: what was done, what was chosen and by whom, what to cite,
and what to check.

It reads nothing but its inputs: the pipeline (whose `about` block carries what the registry says
about each tool), the analysis's name, the Comeni version, the date, and a run's overview. It does
no network or file I/O and reads no clock, so the same inputs give the same page. Mendel serves
the report for a kept pipeline and puts it in the download bundle; Wiener serves it for a run.

## Layers

- `facts.py` works out everything the report states, once. Internal ideas become plain words here,
  through `wording.py`, so later layers never meet a tier or a value source.
- `sections/` holds one class per heading. A section returns nothing when it has nothing to say,
  and tables and figures are numbered in the order they appear.
- `render/` lays section models out as one self-contained HTML page or as Markdown.

`build_report(inputs, fmt)` runs all three.
