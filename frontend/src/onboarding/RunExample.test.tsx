import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { RunExample } from "./RunExample";

/** Run the example, at the tour's stop 7: download the test data, tick it, run it. */

let view: { offered: boolean; size: number; minutes: number; measured_on: string;
            status: { state: string; done?: number; total?: number; why?: string | null }; folder: string | null };
let asked: string[];
let dataState: string;

beforeEach(() => {
  asked = [];
  dataState = "done";
  view = { offered: true, size: 9_282_732, minutes: 6, measured_on: "a laptop, 8 cores, 16 GB",
           status: { state: "absent", total: 9_282_732 }, folder: null };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    asked.push(`${method} ${url}`);
    const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
    if (url.endsWith("/onboarding/example/data") && method === "POST") {
      view = { ...view, status: { state: "ready", done: view.size, total: view.size }, folder: "/refs/comeni-example/rnaseq" };
      return json(view, 202);
    }
    if (url.endsWith("/onboarding/example/data")) return json(view);
    if (url.endsWith("/data/ex1") && method === "GET") return json({ folders: [], references: [], state: dataState });
    if (url.endsWith("/data/ex1/folders") || url.endsWith("/data/ex1/references")) return json({ folders: [], references: [], state: "done" });
    if (url.endsWith("/bindings")) return json({ missing: [], params: {}, data: {} });
    if (url.endsWith("/bundle")) return new Response(new Blob(["zip"]), { status: 200 });
    if (url.endsWith("/api/artifacts")) return json({ artifact_id: "a1" });
    if (url.endsWith("/api/runs")) return json({ run_id: "r7" });
    return json({});
  }));
});

function show(next = vi.fn()) {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <RunExample example="ex1" next={next}><button type="button">Next</button></RunExample>
  </QueryClientProvider>);
  return next;
}

it("offers the window only when the data can be downloaded", async () => {
  view.offered = false;
  show();
  expect(await screen.findByRole("button", { name: "Next" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Run the example…" })).toBeNull();
});

it("shows the size and run time from the manifest", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Run the example…" }));
  const window = screen.getByRole("dialog", { name: "Run the example?" });
  expect(window.textContent).toContain("8.9 MB");
  expect(window.textContent).toContain("About 6 minutes on a laptop, 8 cores, 16 GB");
  expect(window.textContent).toContain("You can skip this and run your own data later.");
});

it("downloads, ticks the data, adds the references and sends the run, in order", async () => {
  const next = show();
  fireEvent.click(await screen.findByRole("button", { name: "Run the example…" }));
  fireEvent.click(screen.getByRole("button", { name: "Download and run" }));
  fireEvent.click(await screen.findByRole("button", { name: "Go on to the run" }, { timeout: 4000 }));
  expect(next).toHaveBeenCalledWith({ exampleRun: "r7" });
  const order = ["POST /api/onboarding/example/data", "PUT /api/data/ex1/folders", "POST /api/data/ex1/references", "POST /api/runs"]
    .map((k) => asked.findIndex((a) => a.startsWith(k.split(" ")[0]) && a.endsWith(k.split(" ")[1])));
  expect(order.every((i) => i >= 0)).toBe(true);
  expect([...order].sort((a, b) => a - b)).toEqual(order);
  expect(asked.filter((a) => a.endsWith("/data/ex1/references"))).toHaveLength(2);
  const ticked = (fetch as unknown as { mock: { calls: [string, RequestInit][] } }).mock.calls
    .find(([u, i]) => u.endsWith("/data/ex1/folders") && i?.method === "PUT")!;
  expect(JSON.parse(String(ticked[1].body))).toEqual({ folders: ["/refs/comeni-example/rnaseq"] });
});

it("a failed download says so and lets the tour go on", async () => {
  view.status = { state: "failed", why: "GitHub could not be reached" };
  vi.mocked(fetch).mockImplementationOnce(async () => new Response(JSON.stringify(view), { status: 200, headers: { "Content-Type": "application/json" } }));
  const next = show();
  fireEvent.click(await screen.findByRole("button", { name: "Run the example…" }));
  expect(screen.getByRole("dialog", { name: "Run the example?" }).textContent).toContain("GitHub could not be reached");
  fireEvent.click(screen.getByRole("button", { name: "Go on without the run" }));
  expect(next).toHaveBeenCalledWith();
});

it("Not now leaves stop 7 as it was", async () => {
  const next = show();
  fireEvent.click(await screen.findByRole("button", { name: "Run the example…" }));
  fireEvent.click(screen.getByRole("button", { name: "Not now" }));
  await waitFor(() => expect(screen.queryByRole("dialog", { name: "Run the example?" })).toBeNull());
  expect(next).not.toHaveBeenCalled();
});

it("says one minute, not one minutes", async () => {
  view.minutes = 1;
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Run the example…" }));
  expect(screen.getByRole("dialog", { name: "Run the example?" }).textContent).toContain("About 1 minute on");
});
