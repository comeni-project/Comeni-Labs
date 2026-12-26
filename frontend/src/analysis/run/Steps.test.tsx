import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { makeClient } from "../../app/queryClient";
import { routes } from "../../app/router";
import { DIGEST, RUN, stubRunServers } from "./fixtures";

function at(path: string, graph?: unknown) {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")], graph });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<QueryClientProvider client={makeClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}

afterEach(() => vi.unstubAllGlobals());

it("selected step survives switching graph to timeline", async () => {
  const router = at("/a/d1/run/r1/steps?step=star_align");
  expect(await screen.findByRole("heading", { name: "Align reads" })).toBeTruthy();
  expect((await screen.findByTestId("living-node-star_align")).getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "Timeline" }));
  await waitFor(() => expect(screen.getByTestId("gantt-star_align").getAttribute("aria-pressed")).toBe("true"));
  expect(new URLSearchParams(router.state.location.search).get("step")).toBe("star_align");
  expect(screen.getByRole("heading", { name: "Align reads" })).toBeTruthy();
});

it("clicking a gantt bar selects that step's tasks", async () => {
  const router = at("/a/d1/run/r1/steps?view=timeline");
  fireEvent.click(await screen.findByTestId("gantt-samtools_sort"));
  expect(await screen.findByRole("heading", { name: "Sort alignments" })).toBeTruthy();
  expect(new URLSearchParams(router.state.location.search).get("step")).toBe("samtools_sort");
  // One row a sample: two seen, the third still to come.
  expect((await screen.findByTestId("task-row-WT_REP1")).textContent).toContain("done");
  expect(screen.getByTestId("task-row-WT_REP2").textContent).toContain("running");
  expect(screen.getByTestId("task-row-RAP1 (late)").textContent).toContain("did not run");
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
  expect(screen.queryByText("did not run")).toBeNull();
  expect(screen.queryByTestId("living-node-star_align")).toBeNull();
  fireEvent.click(star);
  await waitFor(() => expect(star.getAttribute("aria-pressed")).toBe("true"));
});
