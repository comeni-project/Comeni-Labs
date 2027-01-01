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
  id: "cccc3333", phase: "running", executor: "local", runner: "local", name: null, submitted_by: "operator",
  sent_by: "analysis", analysis: "aaaa1111",
  submitted_at: "2026-11-16T09:00:00Z", ended_at: null,
  tasks_done: 14, tasks_seen: 24, run_identity: DIGEST,
};

const NODES = [
  { id: "fastp", process: "fastp", done: 24, total: 24, running: 0, failed: 0, attempts: 24 },
  { id: "star", process: "STAR", done: 10, total: 24, running: 4, failed: 0, attempts: 14 },
  { id: "fc", process: "featureCounts", done: 0, total: 0, running: 0, failed: 0, attempts: 0 },
  { id: "mqc", process: "MultiQC", done: 0, total: 0, running: 0, failed: 0, attempts: 0 },
];
const HERE = { name: "local", label: "This computer", kind: "local", kind_label: "", detail: "20 cores", how_it_runs: "",
               remote: false, destination: "", summary: "", problems: [] };

function at({ drafts = [COUNTS, ISOLATES] as unknown[], runs = [RUNNING] as unknown[], model = true,
              wiener = true, posted = vi.fn(), sent = vi.fn(), worker = true as boolean | null } = {}) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/pipeline/drafts") && init?.method === "POST") {
      posted(JSON.parse(String(init.body)));
      return { ok: true, status: 201, json: async () => ({ id: "new1" }) };
    }
    if (init?.method === "PUT" || init?.method === "DELETE") {
      sent(init.method, url);
      return { ok: true, status: 204, json: async () => ({}) };
    }
    if (url.endsWith("/graph") && wiener) return { ok: true, status: 200, json: async () => ({ nodes: NODES }) };
    if (url.includes("/api/runs/latest") && wiener) {
      // As Wiener answers it: each analysis's newest run, by the one key.
      const latest: Record<string, unknown> = {};
      for (const r of runs as { analysis?: string | null; submitted_at: string }[]) {
        const seen = r.analysis ? latest[r.analysis] as { submitted_at: string } | undefined : undefined;
        if (r.analysis && (!seen || r.submitted_at > seen.submitted_at)) latest[r.analysis] = r;
      }
      return { ok: true, status: 200, json: async () => ({ latest }) };
    }
    if (url.endsWith("/api/wiener/runners") && wiener) return { ok: true, status: 200, json: async () => ({ runners: [HERE] }) };
    if (url.endsWith("/api/wiener/workers")) return { ok: true, status: 200, json: async () => ({ present: worker }) };
    if (url.endsWith("/health/ai")) return new Promise(() => {});
    if (url.includes("/api/runs") && !wiener) throw new TypeError("unreachable");
    const body = url.endsWith("/settings/ai") ? { configured: model }
      : url.includes("/pipeline/drafts") ? { drafts, total: drafts.length }
      : url.includes("/api/runs") ? { runs, total: runs.length }
      : url.endsWith("/data/machine")
        ? { cpus: 12, load: 10, busy: 10, memory_gb: 64, memory_free_gb: 33, disk_free_gb: 212, disk_gb: 500 }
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
    expect(setUp.getAttribute("href")).toMatch(/^\/settings\?guide=set-up-a-model&from=%2F.*#models$/);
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

describe("Home (mix H)", () => {
  const analyses = () => screen.findByRole("region", { name: "Analyses" });
  const row = (name: RegExp | string) => screen.getByRole("button", { name });

  it("the bar starts a new analysis", async () => {
    at();
    const bar = await screen.findByRole("textbox", { name: "What do you want to find out?" });
    expect(bar.getAttribute("placeholder")).toBe("Start a new analysis: what do you want to find out?");
  });

  it("a row shows its data and one bar with where it stands, in steps", async () => {
    at();
    await analyses();
    expect(within(row("E. coli isolate assembly QC")).getByText("3 samples · 2 to check")).toBeTruthy();
    expect(within(row("E. coli isolate assembly QC")).getByText("2 choices to review")).toBeTruthy();
    expect(await within(row("Liver RNA-seq counts")).findByText("STAR · 1 of 4 steps done")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/\btasks?\b|\bjobs?\b/);
  });

  it("every place is in the strip, and its card opens on click with this computer's numbers", async () => {
    at();
    const strip = await screen.findByRole("group", { name: "Places to run" });
    const here = await within(strip).findByRole("button", { name: /This computer/ });
    expect(here.textContent).toContain("1 running");
    fireEvent.click(here);
    const card = await screen.findByRole("dialog", { name: "This computer" });
    expect(await within(card).findByText("10 of 12 cores")).toBeTruthy();
    expect(within(card).getByText("31 of 64 GB")).toBeTruthy();
    expect(within(card).getByText("212 GB free")).toBeTruthy();
    expect(within(card).getByRole("link", { name: "Watch" })).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "This computer" })).toBeNull());
  });

  it("needs you names each analysis's reasons", async () => {
    at();
    const needs = await screen.findByRole("region", { name: "Needs you" });
    expect(within(needs).getByText("E. coli isolate assembly QC")).toBeTruthy();
    expect(within(needs).getByText("2 to check in Data · 2 choices to review in Build")).toBeTruthy();
  });

  it("on a quiet day needs you says so and the other blocks shrink to a line", async () => {
    at({ drafts: [COUNTS], runs: [] });
    expect(await screen.findByText("Nothing needs you")).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "New results" })).getByText("None this week")).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "Updates" })).getByText("Up to date")).toBeTruthy();
  });

  it("selecting a row shows it in the right column, and Esc brings the overview back", async () => {
    at();
    await analyses();
    fireEvent.click(row("E. coli isolate assembly QC"));
    expect(await screen.findByRole("complementary", { name: "E. coli isolate assembly QC, selected" })).toBeTruthy();
    expect(screen.getByText("This pipeline has not been kept yet. Open it in Build to see it.")).toBeTruthy();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(await screen.findByRole("complementary", { name: "Overview" })).toBeTruthy();
  });

  it("only a run in progress is the selected analysis's main button", async () => {
    at({ runs: [{ ...RUNNING, phase: "queued" }] });
    await analyses();
    fireEvent.click(row("Liver RNA-seq counts"));
    const preview = await screen.findByRole("complementary", { name: "Liver RNA-seq counts, selected" });
    const waiting = await within(preview).findByRole("link", { name: "Open the run" });
    expect(waiting.className).not.toContain("bg-action");
    expect(within(preview).queryByRole("link", { name: "Watch the run" })).toBeNull();
    expect(within(preview).getByText("Sent")).toBeTruthy();
    expect(within(preview).getByText("Runs on")).toBeTruthy();
  });

  it("a running analysis's main button is to watch it", async () => {
    at();
    await analyses();
    fireEvent.click(row("Liver RNA-seq counts"));
    const preview = await screen.findByRole("complementary", { name: "Liver RNA-seq counts, selected" });
    expect((await within(preview).findByRole("link", { name: "Watch the run" })).className).toContain("bg-action");
  });

  it("the sentence bar is only for words: the folder start lives in New analysis", async () => {
    at({ model: false });
    await analyses();
    const bar = screen.getByRole("form", { name: "describe a new analysis" });
    expect(within(bar).queryByRole("button", { name: /Add a folder/ })).toBeNull();
    // Without a model the bar says so, and its button is to set one up: no link line under it.
    const setUp = await within(bar).findByRole("link", { name: "Set up a model" });
    expect(setUp.getAttribute("href")).toMatch(/^\/settings\?guide=set-up-a-model&from=%2F.*#models$/);
    expect(within(bar).queryByRole("button", { name: "Start" })).toBeNull();
  });

  it("without a model, Describe it offers a button to set one up and no empty box", async () => {
    at({ model: false });
    await analyses();
    fireEvent.click(screen.getByRole("button", { name: "New analysis" }));
    const start = await screen.findByRole("dialog", { name: "New analysis" });
    expect(await within(start).findByRole("link", { name: "Set up a model" })).toBeTruthy();
    expect(within(start).queryByRole("textbox")).toBeNull();
  });

  it("New analysis in the list's header opens the three ways to start one", async () => {
    at();
    await analyses();
    fireEvent.click(screen.getByRole("button", { name: "New analysis" }));
    const start = await screen.findByRole("dialog", { name: "New analysis" });
    expect(within(start).getByRole("heading", { name: "Describe it" })).toBeTruthy();
    expect(within(start).getByRole("button", { name: "Add a folder or files" })).toBeTruthy();
    expect(within(start).getByRole("button", { name: "Choose a file" })).toBeTruthy();
  });

  it("clicking anywhere but a row or the preview clears the selection", async () => {
    at();
    await analyses();
    fireEvent.click(row("E. coli isolate assembly QC"));
    const preview = await screen.findByRole("complementary", { name: "E. coli isolate assembly QC, selected" });
    fireEvent.mouseDown(preview);
    expect(screen.getByRole("complementary", { name: "E. coli isolate assembly QC, selected" })).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("heading", { level: 2, name: "Analyses" }));
    expect(await screen.findByRole("complementary", { name: "Overview" })).toBeTruthy();
  });

  it("right-click opens the row's menu, and an empty name is refused without sending anything", async () => {
    const sent = vi.fn();
    at({ sent });
    await analyses();
    await within(row("Liver RNA-seq counts")).findByText("STAR · 1 of 4 steps done");  // its run has arrived
    fireEvent.contextMenu(row("Liver RNA-seq counts"));
    const menu = screen.getByRole("menu", { name: "Liver RNA-seq counts menu" });
    expect(within(menu).getAllByRole("menuitem").map((b) => b.textContent))
      .toEqual(["OpenEnter", "Open in Build", "Run again", "RenameF2", "Pin", "Download…", "Delete…"]);
    fireEvent.click(within(menu).getByRole("menuitem", { name: /Rename/ }));
    const field = screen.getByRole("textbox", { name: "New name" });
    fireEvent.change(field, { target: { value: "  " } });
    fireEvent.keyDown(field, { key: "Enter" });
    expect(screen.getByText("A name is needed.")).toBeTruthy();
    expect(sent).not.toHaveBeenCalled();
  });

  it("delete asks first, then deletes the analysis", async () => {
    const sent = vi.fn();
    at({ sent });
    await analyses();
    fireEvent.click(screen.getByRole("button", { name: "E. coli isolate assembly QC menu" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Delete…" }));
    const ask = screen.getByRole("alertdialog", { name: "Delete E. coli isolate assembly QC" });
    fireEvent.click(within(ask).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(sent).toHaveBeenCalledWith("DELETE", "/api/pipeline/drafts/bbbb2222"));
  });

  it("the needs you filter and the search narrow the list", async () => {
    at();
    const list = await analyses();
    fireEvent.click(within(list).getByRole("button", { name: /Needs you/ }));
    expect(within(list).queryByRole("button", { name: "Liver RNA-seq counts" })).toBeNull();
    fireEvent.click(within(list).getByRole("button", { name: /^All/ }));
    fireEvent.change(within(list).getByRole("searchbox"), { target: { value: "liver" } });
    expect(within(list).queryByRole("button", { name: "E. coli isolate assembly QC" })).toBeNull();
    expect(within(list).getByRole("button", { name: "Liver RNA-seq counts" })).toBeTruthy();
  });

  it("a pin puts the analysis in its own group first", async () => {
    at();
    await analyses();
    fireEvent.contextMenu(row("E. coli isolate assembly QC"));
    fireEvent.click(screen.getByRole("menuitem", { name: "Pin" }));
    const pinned = screen.getByRole("list", { name: "Pinned" });
    expect(within(pinned).getByRole("button", { name: "E. coli isolate assembly QC" })).toBeTruthy();
    localStorage.clear();
  });

  it("home never renders a contract id", async () => {
    at();
    await analyses();
    expect(document.body.textContent).not.toContain("nf-core/quast");
  });

  it("the rail lists recent analyses", async () => {
    at();
    const recent = await screen.findByRole("group", { name: "Recent" });
    expect(within(recent).getAllByRole("link").map((a) => a.textContent))
      .toEqual([expect.stringContaining("Liver RNA-seq counts"), expect.stringContaining("E. coli")]);
  });

  it("still lists the analyses when Wiener is unreachable, and says where runs go is not shown", async () => {
    at({ wiener: false });
    await analyses();
    expect(row("Liver RNA-seq counts")).toBeTruthy();
    expect(await screen.findByText("The run service did not answer, so where runs go is not shown.")).toBeTruthy();
  });
});

describe("Home's queue", () => {
  it("asks whether a worker is here only while runs wait", async () => {
    at({ runs: [RUNNING] });
    await screen.findByRole("group", { name: "Places to run" });
    const asked = () => (fetch as unknown as { mock: { calls: [string][] } }).mock.calls.some(([u]) => String(u).endsWith("/api/wiener/workers"));
    expect(asked()).toBe(false);
  });

  it("says when runs wait and no worker is there to start them", async () => {
    at({ runs: [{ ...RUNNING, phase: "queued" }], worker: false });
    expect(await screen.findByText("No worker is running. Runs wait until one starts.")).toBeTruthy();
  });

  it("says nothing of workers when one is there, or when Redis cannot say", async () => {
    at({ runs: [{ ...RUNNING, phase: "queued" }], worker: null });
    await screen.findByRole("group", { name: "Places to run" });
    expect(screen.queryByText(/No worker is running/)).toBeNull();
  });

  it("a waiting run's card says its place in the queue", async () => {
    at({ runs: [{ ...RUNNING, phase: "queued" }] });
    fireEvent.click(await screen.findByRole("button", { name: /This computer/ }));
    const card = await screen.findByRole("dialog", { name: "This computer" });
    expect(within(card).getByText("Next to start")).toBeTruthy();
  });
});

describe("Home's runs", () => {
  it("a Forge test run is counted at its place but never named", async () => {
    at({ runs: [{ ...RUNNING, id: "f1", name: "forge test: nf-core/quast@5.3.0", sent_by: "forge", analysis: null,
                 run_identity: "sha256:" + "f".repeat(64) }] });
    const here = await screen.findByRole("button", { name: /This computer/ });
    fireEvent.click(here);
    const card = await screen.findByRole("dialog", { name: "This computer" });
    expect(within(card).getByText("A tool test")).toBeTruthy();
    expect(document.body.textContent).not.toContain("nf-core/quast");
  });
});

it("opening a running analysis opens its live run", async () => {
  const router = at();
  const liver = await screen.findByRole("button", { name: "Liver RNA-seq counts" });
  fireEvent.click(liver);
  // Once the run is known (the preview offers to watch it), opening the row goes to it.
  await screen.findByRole("link", { name: "Watch the run" });
  fireEvent.doubleClick(liver);
  await waitFor(() => expect(router.state.location.pathname).toBe("/a/aaaa1111/run/cccc3333"));
});

it("hovering a running analysis's bar shows its steps done, running and to come", async () => {
  at();
  const liver = await screen.findByRole("button", { name: "Liver RNA-seq counts" });
  const bar = await within(liver.closest("li")!).findByRole("img", { name: /steps done/ });
  fireEvent.mouseEnter(bar.parentElement!);
  const card = await screen.findByRole("tooltip");
  expect(card.textContent).toMatch(/1\s*done/);
  expect(card.textContent).toMatch(/1\s*running/);
  expect(card.textContent).toMatch(/2\s*to come/);
});

it("hovering a queued analysis's bar shows its place's queue, this one marked", async () => {
  const waiting = { ...RUNNING, id: "q1", phase: "queued", submitted_at: "2026-11-16T10:00:00Z" };
  at({ runs: [waiting] });
  const liver = await screen.findByRole("button", { name: "Liver RNA-seq counts" });
  const li = liver.closest("li")!;
  const bar = await within(li).findByRole("img", { name: /queued|waiting|queue/i });
  fireEvent.mouseEnter(bar.parentElement!);
  const card = await screen.findByRole("tooltip");
  expect(card.textContent).toContain("queue");
  expect(within(card).getByText("Liver RNA-seq counts").closest("[data-current]")).toBeTruthy();
});

it("a queued analysis says where and what is ahead; Running and Queued are counted apart", async () => {
  const going = { ...RUNNING, id: "g1" };
  const waiting = { ...RUNNING, id: "q1", phase: "queued", analysis: "bbbb2222", submitted_at: "2026-11-16T10:00:00Z" };
  at({ runs: [going, waiting] });
  const isolates = await screen.findByRole("button", { name: "E. coli isolate assembly QC" });
  expect(await within(isolates.closest("li")!).findByRole("img", { name: "Queued · Next to start" })).toBeTruthy();
  expect((await screen.findByRole("button", { name: /^Running/ })).textContent).toContain("1");
  expect(screen.getByRole("button", { name: /^Queued/ }).textContent).toContain("1");
});
