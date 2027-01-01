import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { Usage } from "./Usage";

const GiB = 2 ** 30;
const curve = (name: string, points: [number, number][]) =>
  ({ name, kind: "exact", unit: "", points: points.map(([at_ms, value]) => ({ at_ms, value })) });
const SERIES = {
  from_ms: 0, to_ms: 100_000, open: false, bin_ms: 1000, reported_resources: true,
  curves: [
    curve("cpu reserved", [[0, 4], [50_000, 8], [100_000, 0]]),
    curve("cpu used", [[0, 3], [50_000, 6], [100_000, 0]]),
    curve("memory reserved", [[0, 16 * GiB], [50_000, 24 * GiB], [100_000, 0]]),
  ],
};
const TIMELINE = { from_ms: 0, to_ms: 100_000, open: false, lanes: [
  { process: "STAR_ALIGN", declared: true, rows: 1, dense: 0, bars: [{ task_id: 1, attempt: 1, status: "COMPLETED", start_ms: 0, end_ms: 50_000, row: 0 }] },
  { process: "SAMTOOLS_SORT", declared: true, rows: 1, dense: 0, bars: [{ task_id: 2, attempt: 1, status: "COMPLETED", start_ms: 50_000, end_ms: 100_000, row: 0 }] },
] };
const TASKS = { total: 2, tasks: [
  { task_id: 1, process: "STAR_ALIGN", status: "COMPLETED", attempts: 1, latest_exit: 0, tag: "s1", peak_rss_bytes: 2.1 * GiB, realtime_ms: 195_000, pct_cpu: 45, history: [] },
  { task_id: 2, process: "SAMTOOLS_SORT", status: "COMPLETED", attempts: 1, latest_exit: 0, tag: "s1", peak_rss_bytes: 4.6 * GiB, realtime_ms: 213_000, pct_cpu: 64, history: [] },
] };
const ROWS = [
  { process: "STAR_ALIGN", memory_peak_bytes: 2.1 * GiB, memory_asked_bytes: 4 * GiB, realtime_ms: 195_000 },
  { process: "SAMTOOLS_SORT", memory_peak_bytes: 4.6 * GiB, memory_asked_bytes: 8 * GiB, realtime_ms: 213_000 },
];
const NAMES: Record<string, string> = { STAR_ALIGN: "Align reads", SAMTOOLS_SORT: "Sort alignments" };

function at({ series = SERIES, here = true } = {}) {
  vi.stubGlobal("fetch", vi.fn().mockImplementation((url: string) => {
    const u = String(url);
    const body = u.includes("/series") ? series : u.includes("/timeline") ? TIMELINE : u.includes("/tasks") ? TASKS
      : u.includes("/data/machine") ? { cpus: 20, memory_gb: 32, load: 1, memory_free_gb: 20 } : {};
    return Promise.resolve({ ok: true, status: 200, json: async () => body });
  }));
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Usage runId="r1" live={false} here={here} rows={ROWS as never} nameOf={(p) => NAMES[p] ?? p} order={["STAR_ALIGN", "SAMTOOLS_SORT"]} />
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

it("gives the run's figures", async () => {
  at();
  const figures = await screen.findByRole("list", { name: "What it used, in figures" });
  expect(within(figures).getByText("Most cores used at once").parentElement!.textContent).toContain("6");
  expect(within(figures).getByText("Most memory one step used").parentElement!.textContent).toContain("Sort alignments");
  expect(within(figures).getByText("Longest step").parentElement!.textContent).toContain("Sort alignments");
});

it("draws one timeline row a step, in the pipeline's order, with its time and peak", async () => {
  at();
  const rows = await screen.findAllByTestId("usage-step");
  expect(rows.map((r) => r.dataset.step)).toEqual(["Align reads", "Sort alignments"]);
  expect(rows[0].textContent).toMatch(/3m 15s · 2\.1 GB/);
});

it("pointing at a moment says which steps ran and what was held", async () => {
  at();
  const plot = await screen.findByTestId("usage-plot");
  plot.getBoundingClientRect = () => ({ left: 0, width: 1000, top: 0, height: 200, right: 1000, bottom: 200, x: 0, y: 0, toJSON() {} });
  fireEvent.mouseMove(plot, { clientX: 250, clientY: 50 });
  const card = await screen.findByRole("tooltip");
  expect(card.textContent).toContain("Align reads");
  expect(card.textContent).not.toContain("Sort alignments");
  expect(within(card).getByText("Cores").nextElementSibling!.textContent).toBe("3");
});

it("a run here is drawn against this computer", async () => {
  at();
  expect(await screen.findByText("this computer, 20 cores")).toBeTruthy();
});

it("a run on another place draws no limit", async () => {
  at({ here: false });
  await screen.findByTestId("usage-plot");
  expect(screen.queryByText(/this computer/)).toBeNull();
});

it("a run that recorded no use says so instead of drawing empty axes", async () => {
  at({ series: { ...SERIES, curves: [], reported_resources: false } });
  expect(await screen.findByText("This run recorded no use of its place.")).toBeTruthy();
  expect(screen.queryByTestId("usage-plot")).toBeNull();
});

it("an answer with no curves is read as no use, never a crash", async () => {
  at({ series: {} as typeof SERIES });
  expect(await screen.findByText("This run recorded no use of its place.")).toBeTruthy();
});
