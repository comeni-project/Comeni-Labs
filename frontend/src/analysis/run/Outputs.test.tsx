import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

// In the order Wiener lists them: by process name, not by the pipeline.
const FILES = [
  { process: "multiqc", name: "report.html", size_bytes: 2048, viewable: true, kind: "log" },
  { process: "samtools_sort", name: "WT_REP1.bam", size_bytes: 3_100_000, viewable: false, kind: "alignment" },
  { process: "subread_featurecounts", name: "WT_REP1.featureCounts.tsv", size_bytes: 4200, viewable: true, kind: "table" },
  { process: "subread_featurecounts", name: "WT_REP2.featureCounts.tsv", size_bytes: 4200, viewable: true, kind: "table" },
];
const answer = vi.hoisted(() => ({ results: null as null | object }));
vi.mock("../../wiener/api/client", () => ({
  get: vi.fn(async (url: string) => (url.includes("/measured") ? { facts: [], decided: [] }
    : answer.results ?? { published: true, total: 4, files: FILES })),
}));
const lit: (string[] | null)[] = [];
const shown: { fitTo?: string[] | null; focus?: string | null }[] = [];
vi.mock("./RunCanvas", () => ({
  RunCanvas: (p: { lit: string[] | null; fitTo?: string[] | null; focus?: string | null }) => {
    lit.push(p.lit); shown.push({ fitTo: p.fitTo, focus: p.focus }); return <div data-testid="canvas" />;
  },
}));
vi.mock("./useRuns", () => ({
  useRunDrawing: () => ({ data: {
    steps: [{ id: "samtools_sort" }, { id: "subread_featurecounts" }, { id: "multiqc" }],
    graph: { edges: [{ from_node: "samtools_sort", to_node: "subread_featurecounts" }] },
  } }),
  useRunData: () => ({ kept: true, references: {}, samples: ["WT_REP1", "WT_REP2"].map((key) => ({ key, name: key, files: [] })) }),
  nameOfSample: (_: unknown, key: string) => key,
  factsOf: () => ({ samtools_sort: { does: "Sort alignments" }, subread_featurecounts: { does: "Count reads" } }),
  useRun: () => ({ graph: { data: { nodes: [] } } }),
  useAnalysisRuns: () => ({ list: [] }),
}));

import { Outputs, sampleOf, upstream } from "./Outputs";

function page(live = false) {
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, text: async () => "Geneid\tWT_REP1.bam\nYAL068C\t3\n" })));
  render(<QueryClientProvider client={new QueryClient()}><Outputs draftId="d1" runId="r1" live={live} /></QueryClientProvider>);
}
afterEach(() => { vi.unstubAllGlobals(); lit.length = 0; shown.length = 0; answer.results = null; });

it("a finished run that published nothing says so, and what the pipeline publishes", async () => {
  answer.results = { published: true, total: 0, files: [] };
  page();
  expect(await screen.findByText("This run published no files.")).toBeTruthy();
  const publishes = screen.getByRole("list", { name: "This pipeline publishes" });
  expect(within(publishes).getByText("Count reads")).toBeTruthy();
  expect(screen.queryByText("Nothing published yet.")).toBeNull();
});

it("a run still going says nothing is published yet", async () => {
  answer.results = { published: true, total: 0, files: [] };
  page(true);
  expect(await screen.findByText("Nothing published yet.")).toBeTruthy();
});

it("a finished run with no record of publishing says that, not 'yet'", async () => {
  answer.results = { published: false, total: 0, files: [] };
  page();
  expect(await screen.findByText("This run kept no record of published files.")).toBeTruthy();
  expect(screen.queryByText("Nothing published yet.")).toBeNull();
});

it("opens on what the pipeline made; a table is shown in its folder, not opened in a tab (demo 2026-11-17)", async () => {
  page();
  const results = await screen.findByRole("region", { name: "Your results" });
  expect(within(results).getByText("Count reads")).toBeTruthy();
  expect(await screen.findByRole("button", { name: "Show WT_REP1.featureCounts.tsv in folder" })).toBeTruthy();
  // Only an HTML report opens in a new tab.
  expect(screen.queryByRole("link", { name: /WT_REP1\.featureCounts\.tsv/ })).toBeNull();
});

it("lights where the chosen file came from on the pipeline", async () => {
  page();
  await screen.findByRole("region", { name: "Your results" });
  expect(lit.at(-1)).toEqual(["samtools_sort", "subread_featurecounts"]);
});

it("fits the whole lit path in view rather than opening at size on one step (walk 2026-12-18)", async () => {
  page();
  await screen.findByRole("region", { name: "Your results" });
  expect(shown.at(-1)).toEqual({ fitTo: ["samtools_sort", "subread_featurecounts"], focus: undefined });
});

it("offers no Open for a binary, such as a BAM", async () => {
  page();
  const files = await screen.findByRole("region", { name: "All files" });
  fireEvent.click(await within(files).findByText("WT_REP1.bam"));
  expect(await screen.findByText("BAM · binary")).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Open WT_REP1.bam" })).toBeNull();
});

it("groups files by sample, each group folding, and finds a sample", async () => {
  page();
  const files = await screen.findByRole("region", { name: "All files" });
  const wt2 = await within(files).findByRole("button", { name: /^WT_REP2 ?\d+$/ });
  expect(within(files).getByText("WT_REP2.featureCounts.tsv")).toBeTruthy();
  fireEvent.click(wt2);
  expect(wt2.getAttribute("aria-expanded")).toBe("false");
  expect(within(files).queryByText("WT_REP2.featureCounts.tsv")).toBeNull();
  fireEvent.change(within(files).getByRole("textbox", { name: "Find a sample or file" }), { target: { value: "rep2" } });
  expect(within(files).getByText("WT_REP2.featureCounts.tsv")).toBeTruthy();
  expect(within(files).queryByText("WT_REP1.bam")).toBeNull();
});

it("lists a sample's result first, then its files in pipeline order (walk 2026-11-17)", async () => {
  page();
  const files = await screen.findByRole("region", { name: "All files" });
  const names = (await within(files).findAllByText(/^WT_REP1\./)).map((n) => n.textContent);
  expect(names).toEqual(["WT_REP1.featureCounts.tsv", "WT_REP1.bam"]);
});

// What a file is, Wiener says: `packages/wiener-api/tests/test_outputs.py`.
it("names a file's sample and its upstream from names and the graph", () => {
  expect(sampleOf("WT_REP10.bam", ["WT_REP1", "WT_REP10"])).toBe("WT_REP10");
  expect(sampleOf("genome.fasta.fai", ["WT_REP1"])).toBeNull();
  expect(upstream("c", [{ from_node: "a", to_node: "b" }, { from_node: "b", to_node: "c" }]).sort()).toEqual(["a", "b"]);
});
