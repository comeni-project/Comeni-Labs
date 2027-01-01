import recorded from "../testing/wiener-kinds.json";
import type { WienerKinds } from "../wiener/kinds";
import { describe, expect, it } from "vitest";

import type { components } from "../api/schema";
import type { components as wiener } from "../wiener/api/schema";
import { jumpTargets } from "./jump";

type DraftRow = components["schemas"]["DraftRow"];
type RunRow = wiener["schemas"]["RunRow"];

const draft = (id: string, name: string, updated_at: string, steps = 6) =>
  ({ id, name, updated_at, steps }) as DraftRow;
const run = (id: string, name: string, phase = "running") =>
  ({ id, name, phase, submitted_at: "2026-10-19T09:00:00Z" }) as RunRow;

const DRAFTS = [
  draft("d1", "rnaseq-star", "2026-10-18T10:00:00Z"),
  draft("d2", "chip-peaks", "2026-10-19T10:00:00Z", 3),
];
const RUNS = [run("b71e04d2aaaa", "star-test"), run("c0ffee000000", "", "failed")];

it("matches a pipeline by name and a run by name, ignoring case", () => {
  const found = jumpTargets("STAR", DRAFTS, RUNS);
  expect(found.pipelines.map((t) => t.id)).toEqual(["d1"]);
  expect(found.runs.map((t) => t.id)).toEqual(["b71e04d2aaaa"]);
});

it("matches a run by the start of its id", () => {
  expect(jumpTargets("c0ff", DRAFTS, RUNS).runs.map((t) => t.id)).toEqual(["c0ffee000000"]);
});

it("names a run without a name by its short id", () => {
  const unnamed = jumpTargets("c0ff", DRAFTS, RUNS, recorded as WienerKinds).runs[0];
  expect(unnamed.label).toBe("run c0ffee00");
  expect(unnamed.detail).toBe("Went wrong");
  expect(unnamed.phase).toBe("failed");
});

it("lists at most eight of each", () => {
  const many = Array.from({ length: 9 }, (_, i) => draft(`p${i}`, `star-${i}`, `2026-10-0${i + 1}T00:00:00Z`));
  expect(jumpTargets("star", many, []).pipelines).toHaveLength(8);
});

it("lists the newest pipelines first when nothing is typed", () => {
  const found = jumpTargets("", DRAFTS, RUNS);
  expect(found.pipelines.map((t) => t.id)).toEqual(["d2", "d1"]);
  expect(found.runs.map((t) => t.id)).toEqual(["b71e04d2aaaa", "c0ffee000000"]);
});

it("goes where Home's links go", () => {
  const found = jumpTargets("", DRAFTS, RUNS);
  expect(found.pipelines[0]).toMatchObject({ kind: "pipeline", to: "/a/d2/build", label: "chip-peaks", detail: "3 steps" });
  expect(found.runs[0]).toMatchObject({ kind: "run", to: "/runs/b71e04d2aaaa", label: "star-test",
    when: "2026-10-19T09:00:00Z" });
});

describe("a pipeline with no name (issue 494)", () => {
  it("is shown by its short id, as Home shows it, and found by it", () => {
    const unnamed = [draft("7031f2449b", "", "2026-10-18T10:00:00Z", 0)];
    expect(jumpTargets("", unnamed, []).pipelines[0].label).toBe("7031f244");
    expect(jumpTargets("7031", unnamed, []).pipelines).toHaveLength(1);
  });
});


describe("tools and data types (usability part 8)", () => {
  const TOOLS = [
    { source: "nf-core", path: "fastqc", tool_version: "0.12.1", state: "imported" },
    { source: "pegi3s", path: "fastqc", tool_version: "0.13.0", state: "not_imported" },
  ] as never[];
  const NAMES = { "annotation.gtf": "gene annotation (GTF)", "fastq.reads": "sequencing reads (FASTQ)" };

  it("lists the tools the Registry matched, with their source, version and whether they are in it", () => {
    const { tools } = jumpTargets("fastqc", [], [], undefined, { tools: TOOLS, names: {} });
    expect(tools.map((t) => [t.label, t.detail])).toEqual([
      ["fastqc", "nf-core · 0.12.1 · in your registry"],
      ["fastqc", "pegi3s · 0.13.0 · not in your registry"],
    ]);
    expect(tools[1].to).toBe("/registry?q=fastqc&module=pegi3s%2Ffastqc");
  });

  it("puts tools named by the words before tools that only read that format", () => {
    const rows = [{ source: "pegi3s", path: "abyss", state: "not_imported" }, { source: "nf-core", path: "fastqc", state: "imported" }] as never[];
    expect(jumpTargets("fastq", [], [], undefined, { tools: rows, names: {} }).tools.map((t) => t.label)).toEqual(["fastqc", "abyss"]);
  });

  it("finds a data type by its name or its id", () => {
    const { types } = jumpTargets("gtf", [], [], undefined, { tools: [], names: NAMES });
    expect(types.map((t) => [t.label, t.detail])).toEqual([["gene annotation (GTF)", "annotation.gtf"]]);
    expect(types[0].to).toBe("/registry/vocabulary");
    expect(jumpTargets("", [], [], undefined, { tools: [], names: NAMES }).types).toEqual([]);
  });

  it("tells two analyses with one name apart", () => {
    const twins = [draft("aaaa1111", "rnaseq", "2026-10-18T10:00:00Z"), draft("bbbb2222", "rnaseq", "2026-10-19T10:00:00Z")];
    expect(jumpTargets("rnaseq", twins, []).pipelines.map((t) => t.detail)).toEqual(["6 steps · bbbb2222", "6 steps · aaaa1111"]);
  });
});
