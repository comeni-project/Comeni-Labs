import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { makeClient } from "../app/queryClient";
import { routes } from "../app/router";

/** Welcome and Home (#511, board `Welcome.dc.html` and `Home.dc.html`). */

const DIGEST = "sha256:" + "a".repeat(64);
const COUNTS = {
  id: "aaaa1111", name: "Liver RNA-seq counts", who: "R. Correia",
  updated_at: "2026-11-16T10:00:00Z", steps: 4, makes: ["counts.matrix"],
  kept: true, changed_since_kept: false, run_identity: DIGEST,
  provenance: { settled: 9, measured: 1, open: 0, optional: 0, by_person: 4, by_model: 0 },
  questions: [], questions_not_named: 0,
  data: { samples: 24, checks: 0, scan: "done", folders: 1 },
};
const ISOLATES = {
  ...COUNTS, id: "bbbb2222", name: "E. coli isolate assembly QC", run_identity: null, kept: false,
  questions: [{ key: "quast.min_contig", kind: "setting", step: "quast", subject: "min_contig", what: "min_contig for quast", why_open: "", candidates: [], closed: true, evidence: [] }], questions_not_named: 1,
  data: { samples: 3, checks: 2, scan: "done", folders: 1 },
};
const RUNNING = {
  id: "cccc3333", phase: "running", executor: "local", name: null, submitted_by: "operator",
  submitted_at: "2026-11-16T09:00:00Z", ended_at: null,
  tasks_done: 14, tasks_seen: 24, run_identity: DIGEST,
};

function at({ drafts = [COUNTS, ISOLATES] as unknown[], runs = [RUNNING] as unknown[], model = true,
              wiener = true, posted = vi.fn() } = {}) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/pipeline/drafts") && init?.method === "POST") {
      posted(JSON.parse(String(init.body)));
      return { ok: true, status: 201, json: async () => ({ id: "new1" }) };
    }
    if (url.endsWith("/health/ai")) return new Promise(() => {});
    if (url.includes("/api/runs") && !wiener) throw new TypeError("unreachable");
    const body = url.endsWith("/settings/ai") ? { configured: model }
      : url.includes("/pipeline/drafts") ? { drafts, total: drafts.length }
      : url.includes("/api/runs") ? { runs, total: runs.length }
      : url.endsWith("/data/machine")
        ? { cpus: 12, load: 10, memory_gb: 64, memory_free_gb: 33, disk_free_gb: 212 }
      : url.includes("/data/tree") ? { path: null, files: 0, folders: [] }
      : url.includes("/api/data/") ? { folders: [], samples: [], references: [], checks: [], files: 0,
                                       scan: { state: "idle" }, rule: {}, fixes: [], kinds: [],
                                       columns: {}, measured: [], unfit: 0 }
      : url.includes("/pipeline/drafts/") ? { id: "new1", name: "", graph: { nodes: [], edges: [] } }
      : {};
    return { ok: true, status: 200, json: async () => body };
  }));
  const router = createMemoryRouter(routes, { initialEntries: ["/"] });
  render(
    <QueryClientProvider client={makeClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

afterEach(() => vi.unstubAllGlobals());

describe("Welcome (issue 702, board WelcomeC)", () => {
  const box = () => screen.getByRole("textbox", { name: "What do you want to find out?" }) as HTMLInputElement;
  const start = () => screen.getByRole("button", { name: "Start building" }) as HTMLButtonElement;

  it("puts the question first, under the comeni/labs logo, with Settings, theme and Help and no rail", async () => {
    at({ drafts: [], runs: [] });
    expect(await screen.findByRole("heading", { level: 1, name: "What do you want to find out?" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "comeni/labs" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Settings" }).getAttribute("href")).toBe("/settings");
    expect(screen.getByRole("button", { name: "Light or dark theme" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Help" })).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Comeni" })).toBeNull();
  });

  it("waits while the box is empty and starts once there is a question", async () => {
    at({ drafts: [], runs: [] });
    await screen.findByRole("heading", { level: 1 });
    expect(start().disabled).toBe(true);
    fireEvent.change(box(), { target: { value: "Is my isolate contaminated?" } });
    expect(start().disabled).toBe(false);
  });

  it("keeps the examples folded until asked, and Use this question fills the box", async () => {
    at({ drafts: [], runs: [] });
    const toggle = await screen.findByRole("button", { name: "Not sure what to ask? See examples" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("button", { name: /Use this question/ })).toBeNull();
    fireEvent.click(toggle);
    const uses = screen.getAllByRole("button", { name: /Use this question/ });
    expect(uses.length).toBeGreaterThan(1);
    fireEvent.click(uses[0]);
    expect(box().value).toMatch(/\?$/);
    expect(screen.queryByRole("button", { name: /Use this question/ })).toBeNull();
  });

  it("choosing a data folder creates an analysis and opens its data", async () => {
    const posted = vi.fn();
    const router = at({ drafts: [], runs: [], posted });
    fireEvent.click(await screen.findByRole("button", { name: /Data folder/ }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/a/new1/data"));
    expect(posted).toHaveBeenCalledOnce();
  });

  it("building step by step opens an empty analysis's Build", async () => {
    const router = at({ drafts: [], runs: [] });
    fireEvent.click(await screen.findByRole("button", { name: "Build a pipeline step by step" }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/a/new1/build"));
  });

  it("without a model it says so, links to Settings, and a folder still starts", async () => {
    at({ drafts: [], runs: [], model: false });
    const setUp = await screen.findByRole("link", { name: "set one up" });
    expect(setUp.getAttribute("href")).toBe("/settings#models");
    fireEvent.change(box(), { target: { value: "Which genes change?" } });
    expect(start().disabled).toBe(true);
    expect((screen.getByRole("button", { name: /Data folder/ }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("draws a quiet pipeline behind the box, hidden from screen readers, that follows the example", async () => {
    at({ drafts: [], runs: [] });
    await screen.findByRole("heading", { level: 1 });
    const drawing = document.querySelector("[data-backdrop]");
    expect(drawing).toBeTruthy();
    expect(drawing!.getAttribute("aria-hidden")).toBe("true");
    expect(drawing!.textContent).toMatch(/STAR|featureCounts/);
  });
});

describe("Home", () => {
  it("says the bar starts a new analysis, and New analysis takes you to it instead of opening an empty one", async () => {
    const posted = vi.fn();
    const router = at({ posted });
    const bar = await screen.findByRole("textbox", { name: "What do you want to find out?" });
    expect(bar.getAttribute("placeholder")).toBe("Start a new analysis: what do you want to find out?");
    fireEvent.click(within(screen.getByRole("region", { name: "Analyses" })).getByRole("button", { name: "+ New analysis" }));
    await waitFor(() => expect(document.activeElement).toBe(bar));
    expect(router.state.location.pathname).toBe("/");
    expect(posted).not.toHaveBeenCalled();
  });

  it("an analysis card shows the data, build and run strip from data_summary", async () => {
    at();
    const analyses = await screen.findByRole("region", { name: "Analyses" });
    const card = within(analyses).getByRole("link", { name: /E\. coli isolate assembly QC/ });
    expect(within(card).getByText("3 samples · 2 to check")).toBeTruthy();
    const strip = within(card).getByRole("list", { name: "Data, Build, Run" });
    expect(within(strip).getAllByRole("listitem").map((li) => li.getAttribute("aria-label")))
      .toEqual(["Data: needs a look", "Build: needs a look", "Run: not yet"]);
    const counts = within(analyses).getByRole("link", { name: /Liver RNA-seq counts/ });
    expect(within(counts).getByRole("listitem", { name: "Run: running" })).toBeTruthy();
  });

  it("puts running now, then needs you, then the analyses", async () => {
    at();
    const running = await screen.findByRole("region", { name: "Running now" });
    expect(within(running).getByText(/14 of 24 tasks/)).toBeTruthy();
    const needs = screen.getByRole("region", { name: "Needs you" });
    expect(within(needs).getByText("E. coli isolate assembly QC")).toBeTruthy();
    expect(within(needs).getByText(/2 to check in Data/)).toBeTruthy();
    const analyses = screen.getByRole("region", { name: "Analyses" });
    expect(running.compareDocumentPosition(needs) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(needs.compareDocumentPosition(analyses) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(analyses).getByRole("button", { name: "+ New analysis" })).toBeTruthy();
  });

  it("running now and needs you are absent when empty", async () => {
    at({ drafts: [COUNTS], runs: [] });
    await screen.findByRole("region", { name: "Analyses" });
    expect(screen.queryByRole("region", { name: "Running now" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Needs you" })).toBeNull();
  });

  it("home never renders a contract id", async () => {
    at();
    await screen.findByRole("region", { name: "Analyses" });
    expect(document.body.textContent).not.toContain("nf-core/quast");
  });

  it("the rail lists recent analyses", async () => {
    at();
    const recent = await screen.findByRole("group", { name: "Recent" });
    expect(within(recent).getAllByRole("link").map((a) => a.textContent))
      .toEqual([expect.stringContaining("Liver RNA-seq counts"), expect.stringContaining("E. coli")]);
  });

  it("this machine shows CPU, memory and disk", async () => {
    at();
    const machine = await screen.findByRole("region", { name: "This machine" });
    await within(machine).findByText("10/12");
    expect(within(machine).getByText("31 GB of 64 GB")).toBeTruthy();
    expect(within(machine).getByText("212 GB")).toBeTruthy();
  });

  it("search narrows the analyses", async () => {
    at();
    const analyses = await screen.findByRole("region", { name: "Analyses" });
    fireEvent.change(within(analyses).getByRole("searchbox"), { target: { value: "liver" } });
    expect(within(analyses).queryByText("E. coli isolate assembly QC")).toBeNull();
    expect(within(analyses).getByText("Liver RNA-seq counts")).toBeTruthy();
  });

  it("still lists the analyses when Wiener is unreachable", async () => {
    at({ wiener: false });
    const analyses = await screen.findByRole("region", { name: "Analyses" });
    expect(within(analyses).getByRole("link", { name: /Liver RNA-seq counts/ })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "Running now" })).toBeNull();
  });
});

describe("Home's runs", () => {
  it("a run that is not an analysis's (a Forge test) is not running now", async () => {
    at({ runs: [{ ...RUNNING, id: "f1", name: "forge test: nf-core/quast@5.3.0", run_identity: "sha256:" + "f".repeat(64) }] });
    await screen.findByRole("region", { name: "Analyses" });
    expect(screen.queryByRole("region", { name: "Running now" })).toBeNull();
    expect(document.body.textContent).not.toContain("nf-core/quast");
  });
});
