import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DownloadMenu } from "./DownloadMenu";

const option = (key: string, label: string, more: object = {}) => ({
  key, label, about: `About ${label}`, default: false, requires: null, notice: "", detail: "", bytes: 0,
  refused: null, ...more });

const GB = 1024 ** 3;
const OPTIONS = [
  option("pipeline", "Pipeline", { default: true }),
  option("docker", "Run with only Docker", { default: true, requires: "pipeline" }),
  option("samples", "Samples", { requires: "pipeline", detail: "12 samples, 24 files", bytes: 38 * GB,
    notice: "Includes your sample names and files." }),
  option("references", "References", { requires: "pipeline", refused: "no reference is annotation.gtf" }),
  option("report", "Report", { default: true }),
  option("letter", "A letter", { detail: "1 page", bytes: 2 * GB }),
];
const run = (id: string, phase: string, day: number, run_identity = "now") => ({
  id, phase, submitted_at: `2026-12-${day}T10:00:00Z`, analysis: "d1", run_identity });

let options: unknown[];
let runs: unknown[];
let clicked: string[];
let kept: { ok: boolean; status: number; body: unknown };
let asked: string[];

beforeEach(() => {
  options = OPTIONS;
  runs = [];
  clicked = [];
  asked = [];
  kept = { ok: true, status: 200, body: {} };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    asked.push(`${init?.method ?? "GET"} ${url}`);
    if (url.endsWith("/download/options") && !kept.ok) return { ok: kept.ok, status: kept.status, json: async () => kept.body };
    const body = url.includes("/download/options") ? options
      : url.includes("/results") ? { files: [], total: 214, bytes: 3 * GB, published: true }
        : url.includes("/api/runs") ? { runs }
          : url.includes("/pipeline/drafts") ? { drafts: [{ id: "d1", run_identity: "now" }] } : {};
    return { ok: true, status: 200, json: async () => body };
  }));
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    clicked.push(this.getAttribute("href")!);
  });
});
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

async function open(onFile = vi.fn()) {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <DownloadMenu draftId="d1" onFile={onFile} /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: "Download" }));
  const panel = await screen.findByRole("dialog", { name: "Download" });
  await within(panel).findByRole("checkbox", { name: /^Pipeline/ });
  const box = (name: RegExp) => within(panel).getByRole("checkbox", { name });
  const go = () => within(panel).getByRole("button", { name: "Download" });
  return { panel, box, go, onFile };
}

describe("DownloadMenu", () => {
  it("ticks what the server ticks, and draws an option it has never heard of", async () => {
    const { panel, box, go } = await open();
    expect(within(panel).getAllByRole("checkbox").slice(0, 6).map((b) => b.getAttribute("aria-label")))
      .toEqual(OPTIONS.map((o) => o.label));
    expect(OPTIONS.filter((o) => (box(new RegExp(`^${o.label}$`)) as HTMLInputElement).checked).map((o) => o.key))
      .toEqual(["pipeline", "docker", "report"]);
    expect(panel).toHaveTextContent("1 page · 2.0 GB");
    fireEvent.click(box(/^A letter/));
    fireEvent.click(go());
    expect(clicked).toEqual(
      ["/api/pipeline/drafts/d1/download?include=pipeline&include=docker&include=report&include=letter"]);
  });

  it("takes what requires an option away with it, and gives back only what is on by default", async () => {
    const { box } = await open();
    fireEvent.click(box(/^Samples/));
    fireEvent.click(box(/^Pipeline/));
    for (const name of [/^Run with only Docker/, /^Samples/]) {
      expect(box(name)).not.toBeChecked();
      expect(box(name)).toBeDisabled();
    }
    fireEvent.click(box(/^Pipeline/));
    expect(box(/^Run with only Docker/)).toBeChecked();
    expect(box(/^Samples/)).not.toBeChecked();
    expect(box(/^Samples/)).toBeEnabled();
  });

  it("asks once, since asking keeps the pipeline", async () => {
    await open();
    expect(asked.filter((a) => a.endsWith("/download/options"))).toEqual(
      ["POST /api/pipeline/drafts/d1/download/options"]);
  });

  it("says why a pipeline cannot be kept, and offers no download", async () => {
    kept = { ok: false, status: 422, body: { detail: "MD0501 a step has no input" } };
    render(<QueryClientProvider client={new QueryClient()}><DownloadMenu draftId="d1" onFile={vi.fn()} /></QueryClientProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Download" }));
    const panel = await screen.findByRole("dialog", { name: "Download" });
    expect(await within(panel).findByRole("alert")).toHaveTextContent("a step has no input");
    expect(within(panel).getByRole("button", { name: "Download" })).toBeDisabled();
    expect(within(panel).queryByRole("link", { name: "Open the report" })).toBeNull();
  });

  it("opens upward, inside the window, when the button is near the bottom", async () => {
    // Home's preview puts Download near the foot of the screen (jsdom's window is 768 tall).
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue(
      { top: 680, bottom: 712, left: 900, right: 1000, width: 100, height: 32, x: 900, y: 680, toJSON: () => ({}) });
    const { panel } = await open();
    expect(panel.dataset.opens).toBe("up");
    expect(parseFloat(panel.style.maxHeight)).toBeLessThanOrEqual(680 - 12);
  });

  it("opens downward where there is room below", async () => {
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue(
      { top: 60, bottom: 92, left: 900, right: 1000, width: 100, height: 32, x: 900, y: 60, toJSON: () => ({}) });
    const { panel } = await open();
    expect(panel.dataset.opens).toBe("down");
    expect(parseFloat(panel.style.maxHeight)).toBeLessThanOrEqual(768 - 92 - 12);
  });

  it("says why a choice cannot be made", async () => {
    const { panel, box } = await open();
    expect(box(/^References/)).toBeDisabled();
    expect(panel).toHaveTextContent("no reference is annotation.gtf");
  });

  it("warns only while the option is ticked, and adds up the sizes", async () => {
    const { panel, box } = await open();
    expect(panel).not.toHaveTextContent("Includes your sample names");
    expect(panel).not.toHaveTextContent("About 38 GB");
    fireEvent.click(box(/^Samples/));
    expect(panel).toHaveTextContent("Includes your sample names and files.");
    expect(panel).toHaveTextContent("About 38 GB");
    fireEvent.click(box(/^A letter/));
    expect(panel).toHaveTextContent("About 40 GB");
  });

  it("offers nothing to download when nothing is ticked", async () => {
    const { box, go } = await open();
    fireEvent.click(box(/^Pipeline/));
    fireEvent.click(box(/^Report$/));
    expect(go()).toBeDisabled();
  });

  it("has no results to offer before a run finishes", async () => {
    runs = [run("r1", "running", 10)];
    const { panel, box } = await open();
    await waitFor(() => expect(panel).toHaveTextContent("No finished run yet"));
    expect(box(/^Results from a run/)).toBeDisabled();
  });

  it("offers finished runs, the newest that succeeded first, and marks an earlier version", async () => {
    runs = [run("r1", "succeeded", 10, "before"), run("r2", "succeeded", 11), run("r3", "failed", 12),
            run("r4", "running", 13)];
    const { panel, box, go } = await open();
    const pick = await within(panel).findByRole("combobox", { name: "Which run" }) as HTMLSelectElement;
    expect(Array.from(pick.options).map((o) => o.value)).toEqual(["r2", "r1", "r3"]);
    expect(pick.options[0].text).toContain("Run 2");
    expect(pick.options[1].text).toContain("earlier version");
    expect(pick.options[0].text).not.toContain("earlier version");
    expect(box(/^Results from a run/)).not.toBeChecked();
    await waitFor(() => expect(panel).toHaveTextContent("214 files · 3.0 GB"));
    fireEvent.change(pick, { target: { value: "r1" } });
    await waitFor(() => expect(box(/^Results from a run/)).toBeEnabled());
    fireEvent.click(box(/^Results from a run/));
    fireEvent.click(go());
    await waitFor(() => expect(clicked).toEqual([
      "/api/pipeline/drafts/d1/download?include=pipeline&include=docker&include=report",
      "/api/runs/r1/results.zip"]));
  });

  it("sends for the results alone when only they are ticked", async () => {
    runs = [run("r1", "succeeded", 10)];
    const { panel, box, go } = await open();
    await waitFor(() => expect(panel).toHaveTextContent("214 files"));
    fireEvent.click(box(/^Results from a run/));
    fireEvent.click(box(/^Pipeline/));
    fireEvent.click(box(/^Report$/));
    fireEvent.click(go());
    expect(clicked).toEqual(["/api/runs/r1/results.zip"]);
  });

  it("opens the report, and gives pipeline.yml alone", async () => {
    const { panel, onFile } = await open();
    expect(within(panel).getByRole("link", { name: "Open the report" }))
      .toHaveAttribute("href", "/api/pipeline/drafts/d1/report");
    fireEvent.click(within(panel).getByRole("button", { name: "Just pipeline.yml" }));
    expect(onFile).toHaveBeenCalledOnce();
  });

  it("closes on Escape and gives focus back", async () => {
    const { panel } = await open();
    fireEvent.keyDown(panel, { key: "Escape" });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByRole("button", { name: "Download" })).toHaveFocus();
  });
});
