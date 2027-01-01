import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { makeClient } from "../../app/queryClient";
import { routes } from "../../app/router";
import { DIGEST, RUN, stubRunServers } from "./fixtures";

function at(path: string, graph?: unknown, rows?: object[]) {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")], graph });
  if (rows) withRows(rows);
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<QueryClientProvider client={makeClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}

afterEach(() => vi.unstubAllGlobals());

function withRows(rows: object[]) {
  const inner = globalThis.fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) =>
    String(url).endsWith("/overview")
      ? { ok: true, status: 200, json: async () => ({ rows, steps_declared: 2, steps_finished: 2 }) }
      : inner(url, init)));
}

const SORT_ROW = { process: "SAMTOOLS_SORT", tasks: 3, done: 1, memory_peak_bytes: 1.2e9, memory_asked_bytes: 4 * 2 ** 30,
                   realtime_ms: 61_000, cpus_asked: 2, cpu_used_pct: 99, read_bytes: 180 * 2 ** 20, write_bytes: 102 * 2 ** 20 };

it("clicking a step on the canvas picks it, and the pick is in the address", async () => {
  const router = at("/a/d1/run/r1/steps");
  fireEvent.click(await screen.findByTestId("living-node-samtools_sort"));
  expect(await screen.findByRole("heading", { name: "Sort alignments" })).toBeTruthy();
  expect(new URLSearchParams(router.state.location.search).get("step")).toBe("samtools_sort");
  expect(screen.queryByRole("button", { name: "Timeline" })).toBeNull();
  // One row a sample: two seen, the third still to come.
  expect((await screen.findByTestId("task-row-WT_REP1")).textContent).toContain("done");
  expect(screen.getByTestId("task-row-WT_REP2").textContent).toContain("running");
  expect(screen.getByTestId("task-row-RAP1 (late)").textContent).toContain("did not run");
  // On a finished run nothing is waiting: a sample with no task did not run, in its status too.
  expect(within(screen.getByTestId("task-row-RAP1 (late)")).queryByText("waiting")).toBeNull();
});

it("a picked step has a summary and a trace-style table", async () => {
  at("/a/d1/run/r1/steps?step=samtools_sort", undefined, [SORT_ROW]);
  const summary = await screen.findByRole("list", { name: "The step, in figures" });
  expect(summary.textContent).toContain("Samples1 of 2done");
  expect(summary.textContent).toContain("Longest");
  expect(summary.textContent).toContain("Cores used, of asked");
  expect(summary.textContent).toContain("Peak memory, of asked");
  expect(summary.textContent).toContain("180 MB · 102 MB");
  const heads = within(screen.getByRole("region", { name: "Samples" })).getAllByRole("columnheader").map((h) => h.textContent);
  expect(heads).toEqual(["Sample", "Status", "Attempt", "Ran for", "Cores used", "Peak memory (RSS)", "Exit", ""]);
  const cell = within(await screen.findByTestId("task-row-WT_REP1")).getByTestId("memory");
  expect(cell.textContent).toBe("1.1 GB");
});

it("with no step picked, it opens on the failed step, else the last that ran", async () => {
  at("/a/d1/run/r1/steps");
  expect(await screen.findByRole("heading", { name: "Sort alignments" })).toBeTruthy();
});

it("a run whose pipeline file is gone is drawn from the tasks it recorded, and says so", async () => {
  // #613: the canvas marked a finished run's steps "did not run" when its pipeline file was gone.
  const recorded = (id: string, process: string, done: number, total: number) => ({
    id, process, x: 0, y: 0, width: 0, height: 0, tier: 0, inputs: [], outputs: [],
    done, failed: 0, running: 0, total, attempts: 1,
  });
  at("/a/d1/run/r1/steps", { inferred: true, wires: [], width: 0, height: 0, nodes: [
    recorded("star_align", "STAR_ALIGN", 3, 3), recorded("subread_featurecounts", "SUBREAD_FEATURECOUNTS", 1, 1)] });
  expect(await screen.findByText(/pipeline file is no longer kept/)).toBeTruthy();
  const star = await screen.findByTestId("recorded-star_align");
  expect(star.textContent).toContain("3 of 3");
  expect(screen.getByTestId("recorded-subread_featurecounts").textContent).toContain("done");
  expect(within(screen.getByRole("region", { name: "Pipeline" })).queryByText("did not run")).toBeNull();
  expect(screen.queryByTestId("living-node-star_align")).toBeNull();
  fireEvent.click(star);
  await waitFor(() => expect(star.getAttribute("aria-pressed")).toBe("true"));
});
