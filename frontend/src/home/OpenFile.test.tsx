import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { makeClient } from "../app/queryClient";
import { nameOf, OpenFile } from "./OpenFile";

/** Open a pipeline file (#521): the file's text is sent, never a path, and Build opens. */

function at(answer: { status: number; body: unknown }, posted = vi.fn()) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/pipeline/drafts/import")) posted(JSON.parse(String(init?.body)));
    return { ok: answer.status < 400, status: answer.status, json: async () => answer.body };
  }));
  const router = createMemoryRouter([
    { path: "/", element: <OpenFile className="" /> },
    { path: "/a/:draft/build", element: <p>build page</p> },
  ], { initialEntries: ["/"] });
  render(<QueryClientProvider client={makeClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}

function choose(text: string) {
  const file = new File([text], "pipeline.yml", { type: "application/yaml" });
  fireEvent.change(screen.getByLabelText("Pipeline file"), { target: { files: [file] } });
}

describe("OpenFile", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends the file's text and opens Build, carrying what moved", async () => {
    const posted = vi.fn();
    const router = at({ status: 201, body: { draft_id: "d1", session_id: "s1", kept: false,
                                             differences: ["align.threads: 4 in the file, 8 now"] } }, posted);
    choose("version: 10\n");
    await waitFor(() => expect(router.state.location.pathname).toBe("/a/d1/build"));
    expect(posted).toHaveBeenCalledWith({ text: "version: 10\n", name: "" });
    expect(router.state.location.state).toEqual({ differences: ["align.threads: 4 in the file, 8 now"] });
  });

  it("names the analysis after the file, unless it is the generic pipeline.yml", () => {
    expect(nameOf("pipeline.yml")).toBe("");
    expect(nameOf("liver-counts.yaml")).toBe("liver-counts");
  });

  it("shows the server's reason when the file is refused", async () => {
    at({ status: 422, body: { detail: "this is not readable YAML: broken" } });
    choose("intent: [");
    expect(await screen.findByRole("alert")).toHaveTextContent("this is not readable YAML");
  });
});
