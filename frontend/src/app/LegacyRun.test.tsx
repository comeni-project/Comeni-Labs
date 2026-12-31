import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { LegacyRun } from "./AnalysisFrame";

/** `/runs/:id` moves to the analysis that sent the run, as the run itself says (keys and one
 *  source): never guessed from a pipeline digest two analyses can share. */

afterEach(() => vi.unstubAllGlobals());

function visit(run: object) {
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: true, status: 200, json: async () => run })));
  const router = createMemoryRouter([
    { path: "/runs/:id", element: <LegacyRun fallback={null} /> },
    { path: "/a/:draft/run/:id", element: null },
  ], { initialEntries: ["/runs/r1"] });
  render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}

it("opens a run under the analysis that sent it", async () => {
  const router = visit({ id: "r1", sent_by: "analysis", analysis: "mine", run_identity: "sha256:same" });
  await waitFor(() => expect(router.state.location.pathname).toBe("/a/mine/run/r1"));
});

it("stays put for a run no analysis sent", async () => {
  const router = visit({ id: "r1", sent_by: "hand", analysis: null, run_identity: "sha256:same" });
  await new Promise((done) => setTimeout(done, 50));
  expect(router.state.location.pathname).toBe("/runs/r1");
});
