import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { makeClient } from "../../app/queryClient";
import { routes } from "../../app/router";
import { DIGEST, OTHER, RUN, stubRunServers } from "./fixtures";

/** Run in the analysis frame (#511, board `Run.dc.html`). */

function at(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<QueryClientProvider client={makeClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return router;
}

afterEach(() => vi.unstubAllGlobals());

it("run is disabled while bindings report missing, and each links to data", async () => {
  stubRunServers({ runs: [], bindings: { params: {}, summary: "0 samples", missing: [
    { channel: "reads", type_id: "fastq.reads", why: "no kept sample is fastq.reads" },
    { channel: "fasta", type_id: "genome.fasta", why: "no reference is genome.fasta" },
  ] } });
  at("/a/d1/run");
  const checks = await screen.findByRole("list", { name: "Pre-flight checks" });
  const reads = within(checks).getByTestId("check-missing-0");
  expect(reads.dataset.state).toBe("fail");
  expect(within(reads).getByText("no kept sample is fastq.reads")).toBeTruthy();
  expect(within(reads).getByRole("link", { name: "Open Samples" }).getAttribute("href")).toBe("/a/d1/data/samples");
  expect(within(checks).getByTestId("check-missing-1").querySelector("a")?.getAttribute("href")).toBe("/a/d1/data/references");
  expect((screen.getByRole("button", { name: "Run on this computer" }) as HTMLButtonElement).disabled).toBe(true);
});

it("run is offered with the bindings' summary when nothing is missing", async () => {
  stubRunServers({ runs: [], bindings: { params: { reads: "x" }, summary: "3 samples, 1 reference", missing: [] } });
  at("/a/d1/run");
  const inputs = await screen.findByTestId("check-inputs");
  expect(inputs.dataset.state).toBe("ok");
  expect(inputs.textContent).toContain("3 samples, 1 reference");
  expect((screen.getByRole("button", { name: "Run on this computer" }) as HTMLButtonElement).disabled).toBe(false);
  expect(screen.queryByRole("textbox")).toBeNull();
});

it("the rail lists only this analysis's runs", async () => {
  stubRunServers({ runs: [
    RUN("r1", DIGEST, "2026-11-16T09:00:00Z"),
    RUN("x9", OTHER, "2026-11-16T09:30:00Z"),
    RUN("r2", DIGEST, "2026-11-16T10:00:00Z", "running"),
  ] });
  at("/a/d1/run/r2");
  const rail = await screen.findByRole("list", { name: "Runs of this analysis" });
  const links = await within(rail).findAllByRole("link", { name: /^Run \d/ });
  expect(links.map((l) => l.textContent)).toEqual([expect.stringContaining("Run 2"), expect.stringContaining("Run 1")]);
  expect(links[0].textContent).toContain("now");
  expect(links).toHaveLength(2);
  expect(links[0].getAttribute("href")).toBe("/a/d1/run/r2");
  expect(links[1].getAttribute("href")).toBe("/a/d1/run/r1");
  expect(within(rail).getByRole("link", { name: "+ New run" })).toBeTruthy();
});

it("run opens a new run, with the earlier runs in the rail", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")],
                   bindings: { params: { reads: "x" }, summary: "3 samples", missing: [] } });
  const router = at("/a/d1/run");
  await screen.findByRole("heading", { name: "New run" });
  expect(router.state.location.pathname).toBe("/a/d1/run");
  const rail = await screen.findByRole("list", { name: "Runs of this analysis" });
  expect(within(rail).getByRole("link", { name: /^Run 1/ }).getAttribute("href")).toBe("/a/d1/run/r1");
});


it("a run says where it ran, in its header and in the rail (issue 618)", async () => {
  stubRunServers({ runner: "lab-hpc", runs: [{ ...RUN("r1", DIGEST, "2026-11-16T09:00:00Z"), runner: "lab-hpc", executor: "ssh" }] });
  at("/a/d1/run/r1");
  expect(await screen.findByTestId("run-where")).toHaveTextContent("Ran on Lab HPC · Slurm");
  const rail = await screen.findByRole("list", { name: "Runs of this analysis" });
  expect(await within(rail).findByText(/Lab HPC · done/)).toBeTruthy();
});

it("a run on this computer says so and wears no runner chip", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")] });
  at("/a/d1/run/r1");
  expect(await screen.findByText(/this computer/)).toBeTruthy();
  expect(screen.queryByTestId("run-where")).toBeNull();
});

it("a run offers its report, which opens in a new tab", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")] });
  at("/a/d1/run/r1");
  const report = await screen.findByRole("link", { name: "Open this run's report" });
  expect(report).toHaveAttribute("href", "/api/runs/r1/report");
  expect(report).toHaveAttribute("target", "_blank");
});

it("the console of a remote run offers no shell, and says why", async () => {
  stubRunServers({ runner: "lab-hpc", runs: [{ ...RUN("r1", DIGEST, "2026-11-16T09:00:00Z"), runner: "lab-hpc", executor: "ssh" }] });
  at("/a/d1/run/r1/console");
  expect(await screen.findByTestId("no-shell")).toHaveTextContent("This run's steps run on Lab HPC");
  expect(screen.queryByLabelText("Shell in the run's folder")).toBeNull();
});

/** Wraps the run servers' stub so `/overview` answers with measured steps (usability part 2). */
function withRows(rows: object[]) {
  const inner = globalThis.fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) =>
    String(url).endsWith("/overview")
      ? { ok: true, status: 200, json: async () => ({ rows, steps_declared: 2, steps_finished: 2 }) }
      : inner(url, init)));
}

it("the overview gives the pipeline the page's width, and says the run published no files", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")] });
  at("/a/d1/run/r1");
  const pipeline = await screen.findByTestId("run-pipeline");
  const panel = pipeline.closest("section")!;
  expect(within(panel.parentElement!).queryByRole("list", { name: "Worth a look" })).toBeNull();
  expect((await screen.findByTestId("run-results")).textContent).toBe("This run published no files.");
});

it("hovering a step on the run's canvas says how it went", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")] });
  withRows([{ process: "STAR_ALIGN", tasks: 3, done: 3, memory_peak_bytes: 2.1 * 2 ** 30, memory_asked_bytes: 4 * 2 ** 30,
              realtime_ms: 195_000, cpus_asked: 2, cpu_used_pct: 45.5 }]);
  at("/a/d1/run/r1");
  const pipeline = await screen.findByTestId("run-pipeline");
  (await within(pipeline).findByTestId("living-node-star_align", {}, { timeout: 3000 })).focus();
  const card = await screen.findByTestId("hover-star_align", {}, { timeout: 3000 });
  expect(card.textContent).toContain("2.1 GB of 4.0 GB asked");
  expect(card.textContent).toContain("Click to open in Steps");
});

function runEntry() {
  const inRuns = screen.queryByRole("list", { name: "Runs of this analysis" });
  return screen.getAllByRole("link").find((a) => a.textContent?.startsWith("Run") && !inRuns?.contains(a)
    && a.getAttribute("href")?.startsWith("/a/d1/run"))!;
}

it("the Run entry opens the live run, and its line names the run being viewed", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z"), RUN("r2", DIGEST, "2026-11-16T10:00:00Z", "running")] });
  at("/a/d1/run/r1");
  await screen.findByRole("list", { name: "Runs of this analysis" });
  await waitFor(() => expect(runEntry().getAttribute("href")).toBe("/a/d1/run/r2"));
  expect(runEntry().textContent).toContain("Run 1");
});

it("a running run's Cancel is a button", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z"), RUN("r2", DIGEST, "2026-11-16T10:00:00Z", "running")] });
  const inner = globalThis.fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => (String(url).endsWith("/api/runs/r2")
    ? { ok: true, status: 200, json: async () => ({ run_id: "r2", phase: "running", counts: { succeeded: 1, failed: 0, cached: 0, running: 1, submitted: 0 },
                                                   started_at_ms: 0, ended_at_ms: null }) }
    : inner(url, init))));
  at("/a/d1/run/r2");
  expect(await screen.findByRole("button", { name: "Cancel run" })).toBeTruthy();
});

it("a finished run's Delete is in its menu, not beside Report", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")] });
  at("/a/d1/run/r1");
  const more = await screen.findByRole("button", { name: "More for this run" });
  expect(screen.queryByRole("button", { name: /^Delete/ })).toBeNull();
  fireEvent.click(more);
  expect(await screen.findByRole("menuitem", { name: /Delete this run/ })).toBeTruthy();
});

const MISSING = [
  { channel: "reads", type_id: "fastq.reads", why: "no kept sample is fastq.reads" },
  { channel: "fasta", type_id: "genome.fasta", why: "no reference is genome.fasta" },
];

it("New run lists its problems once, each with its fix", async () => {
  stubRunServers({ runs: [], bindings: { params: {}, summary: "0 samples", missing: MISSING } });
  at("/a/d1/run");
  const problems = await screen.findByRole("region", { name: "Problems" });
  expect(within(problems).getByRole("heading").textContent).toBe("2 problems");
  expect(within(problems).getByText("no kept sample is fastq.reads")).toBeTruthy();
  expect(within(problems).getByRole("link", { name: "Open Samples" }).getAttribute("href")).toBe("/a/d1/data/samples");
  expect(within(problems).getByRole("link", { name: "Add a reference" }).getAttribute("href")).toBe("/a/d1/data/references");
  expect(screen.getByTestId("run-ready").textContent).toBe("2 problems");
  expect(screen.queryByText(/to fix first/)).toBeNull();
});

it("hovering a problem outlines its input in What it reads", async () => {
  stubRunServers({ runs: [], bindings: { params: {}, summary: "0 samples", missing: MISSING } });
  at("/a/d1/run");
  const problems = await screen.findByRole("region", { name: "Problems" });
  fireEvent.mouseEnter(within(problems).getByText("no kept sample is fastq.reads").closest("li")!);
  expect((await screen.findByTestId("reads-reads")).dataset.hovered).toBe("true");
});

it("checks with nothing to check wait for samples, rather than pass", async () => {
  stubRunServers({ runs: [], bindings: { params: {}, summary: "0 samples", missing: MISSING } });
  const inner = globalThis.fetch as unknown as (url: string, init?: RequestInit) => Promise<Response>;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => (/\/api\/data\/d1$/.test(String(url))
    ? { ok: true, status: 200, json: async () => ({ folders: [], files: 0, references: [], checks: [], revision: 1, samples: [], scan: { state: "done" } }) }
    : inner(url, init))));
  at("/a/d1/run");
  const checks = await screen.findByRole("list", { name: "Pre-flight checks" });
  expect(within(checks).getByTestId("check-files").dataset.state).toBe("wait");
  expect(within(checks).getByTestId("check-agree").dataset.state).toBe("wait");
  expect(within(checks).getByTestId("check-files").textContent).toContain("checked once samples are chosen");
});

it("a ready run has no Problems card", async () => {
  stubRunServers({ runs: [], bindings: { params: { reads: "x" }, summary: "3 samples, 1 reference", missing: [] } });
  at("/a/d1/run");
  await screen.findByTestId("check-inputs");
  expect(screen.queryByRole("region", { name: "Problems" })).toBeNull();
});

it("a run that kept no record of its data says its samples are named from its steps", async () => {
  stubRunServers({ runs: [RUN("r1", DIGEST, "2026-11-16T09:00:00Z")], manifest: null });
  at("/a/d1/run/r1");
  expect((await screen.findByTestId("data-not-kept")).textContent)
    .toBe("This run kept no record of its data; its samples are named as its steps recorded them.");
});
