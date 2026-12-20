import { expect, it } from "vitest";

import { samplesOf, type ProcessRow } from "./model";

const row = (process: string, done: number, running = 0) =>
  ({ process, done, running, failed: 0 }) as unknown as ProcessRow;

it("a finished run whose samples went different ways reads as finished", () => {
  // The yeast run (2026-12-20): four samples through STAR, one through HISAT2, and the read
  // length came from the samplesheet, so the measuring step ran for none.
  const rows = [row("TRIMGALORE", 5), row("STAR_ALIGN", 4), row("HISAT2_ALIGN", 1),
                row("MEASURE_FASTQ", 0), row("SAMTOOLS_SORT", 5), row("SUBREAD_FEATURECOUNTS", 5)];
  const perSample = new Set(rows.map((r) => r.process));
  expect(samplesOf(rows, perSample, 5, new Set(["SUBREAD_FEATURECOUNTS"])))
    .toEqual({ finished: 5, inProgress: 0, waiting: 0, total: 5 });
});

it("a sample is not finished until the end of the pipeline has it", () => {
  const rows = [row("TRIMGALORE", 5), row("STAR_ALIGN", 3, 2), row("SUBREAD_FEATURECOUNTS", 2, 1)];
  expect(samplesOf(rows, new Set(rows.map((r) => r.process)), 5, new Set(["SUBREAD_FEATURECOUNTS"])))
    .toEqual({ finished: 2, inProgress: 3, waiting: 0, total: 5 });
});
