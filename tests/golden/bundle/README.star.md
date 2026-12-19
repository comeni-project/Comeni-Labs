# A pipeline built with Comeni Labs

It produces `alignment.bam`. Its steps, in order:

- `index`: `nf-core/star/genomegenerate@2.7.11b`
- `align`: `nf-core/star/align@2.7.11b`

What it does, every choice behind it with who made it and why, and what to cite are in
`report.html`: open it in a browser, and print it to keep a PDF. `pipeline.yml` is the
same record as data.

## Run its test

A small public dataset, pinned to a commit, is downloaded when the test runs. `test-samplesheet.csv` lists them, one sample.
It shows the pipeline runs end to end; it does not show the analysis is correct.

```bash
nextflow run . -profile test,docker --outdir results
```

## Run it on your data

```bash
nextflow run . -profile docker --input <your-samplesheet.csv> --outdir results
```

You need Nextflow and Docker. The curated tools are reference material for a laboratory
to validate; this pipeline is not a validated clinical test.
