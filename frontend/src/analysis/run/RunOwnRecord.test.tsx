import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { stubRunServers } from "./fixtures";
import { factsOf, nameOfSample, useRunData, useRunDrawing } from "./useRuns";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

afterEach(() => vi.unstubAllGlobals());

/** What a run's page knows of its run. */
function Known() {
  const data = useRunData("r1");
  const facts = factsOf(useRunDrawing("r1").data);
  return (
    <p data-testid="known">
      {data.kept ? "kept" : "not kept"}: {data.samples.map((s) => `${s.key}=${s.name}`).join(" ")}; {Object.keys(facts).join(" ")}
    </p>
  );
}

function page() {
  const router = createMemoryRouter([{ path: "/", element: <Known /> }]);
  render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router} /></QueryClientProvider>);
}

it("reads the run's own samples and steps, not the analysis's", async () => {
  stubRunServers();
  page();
  expect(await screen.findByText(/kept: WT_REP1=WT_REP1 WT_REP2=WT_REP2 RAP1=RAP1 \(late\); star_align samtools_sort/)).toBeTruthy();
  const asked = vi.mocked(fetch).mock.calls.map(([url]) => String(url));
  expect(asked.some((url) => url.includes("/pipeline/authoring/") || url.includes("/data/d1"))).toBe(false);
});

it("a run that kept no record names the samples its steps ran, never the analysis's now", async () => {
  stubRunServers({ manifest: null });
  const inner = globalThis.fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>;
  const task = (id: number, tag: string | null) => ({ task_id: id, process: "STAR_ALIGN", status: "COMPLETED", attempts: 1, tag, history: [] });
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => (String(url).includes("/tasks?limit=500")
    ? { ok: true, status: 200, json: async () => ({ tasks: [task(1, "WT_REP1"), task(2, "RAP1"), task(3, "WT_REP1"), task(4, null),
        // A step that does not run per sample tags its task with what it read (a genome): not a sample.
        { ...task(5, "GRCm39"), process: "STAR_GENOMEGENERATE" }], total: 5 }) }
    : inner(url, init))));
  page();
  expect(await screen.findByText(/not kept: RAP1=RAP1 WT_REP1=WT_REP1;/)).toBeTruthy();
  const asked = vi.mocked(fetch).mock.calls.map(([url]) => String(url));
  expect(asked.some((url) => url.includes("/data/d1"))).toBe(false);
});

it("lists what a run sent by hand was given", async () => {
  stubRunServers({ manifest: { data: null, delivered: [
    { at: "/d/a_1.fq", name: "a_1.fq", param: "input", sample: "a", read_at: "/d/a_1.fq" },
    { at: "/d/a_2.fq", name: "a_2.fq", param: "input", sample: "a", read_at: "/d/a_2.fq" },
    { at: "/d/g.fa", name: "g.fa", param: "fasta", sample: null, read_at: "/d/g.fa" }] } });
  page();
  expect(await screen.findByText(/kept: a=a; star_align/)).toBeTruthy();
});

it("calls a sample by its name, and a task of no sample by what it says", () => {
  expect(nameOfSample([{ key: "S1__id_", name: "S1$(id)", files: [] }], "S1__id_")).toBe("S1$(id)");
  expect(nameOfSample([], "genome")).toBe("genome");
});
