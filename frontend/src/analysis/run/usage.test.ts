import { expect, it } from "vitest";

import type { ProcessRow, TimelineData } from "./model";
import { at, figures, limitsOf, overLimit, type Series } from "./usage";

const GiB = 2 ** 30;
const curve = (name: string, points: [number, number][]) =>
  ({ name, unit: "", points: points.map(([at_ms, value]) => ({ at_ms, value })) });
// Two steps: A from 0 to 60 s (4 cores reserved, 3 used, 16 GiB), B from 30 s to 90 s (8 cores, 6 used, 24 GiB).
const SERIES: Series = {
  from_ms: 0, to_ms: 90_000, open: false,
  curves: [
    curve("cpu reserved", [[0, 4], [30_000, 12], [60_000, 8], [90_000, 0]]),
    curve("cpu used", [[0, 3], [30_000, 9], [60_000, 6], [90_000, 0]]),
    curve("memory reserved", [[0, 16 * GiB], [30_000, 40 * GiB], [60_000, 24 * GiB], [90_000, 0]]),
  ],
};
const TIMELINE: TimelineData = {
  from_ms: 0, to_ms: 90_000, open: false,
  lanes: [
    { process: "A", declared: true, rows: 1, dense: 0, bars: [{ task_id: 1, attempt: 1, status: "COMPLETED", start_ms: 0, end_ms: 60_000, row: 0 }] },
    { process: "B", declared: true, rows: 1, dense: 0, bars: [{ task_id: 2, attempt: 1, status: "COMPLETED", start_ms: 30_000, end_ms: 90_000, row: 0 }] },
  ],
};
const ROWS = [
  { process: "A", memory_peak_bytes: 10 * GiB, memory_asked_bytes: 16 * GiB, realtime_ms: 60_000 },
  { process: "B", memory_peak_bytes: 14 * GiB, memory_asked_bytes: 24 * GiB, realtime_ms: 55_000 },
] as unknown as ProcessRow[];
const MACHINE = { cpus: 20, memory_gb: 32 } as Parameters<typeof limitsOf>[1];

it("this computer's run is measured against this computer; another place's against nothing", () => {
  expect(limitsOf(true, MACHINE)).toEqual({ cores: 20, memoryBytes: 32 * GiB });
  expect(limitsOf(false, MACHINE)).toBeNull();
  expect(limitsOf(true, undefined)).toBeNull();
});

it("the figures are the peak cores used, the heaviest step, core-hours and the longest step", () => {
  const f = figures(SERIES, ROWS);
  expect(f.peakCores).toBe(9);
  expect(f.heaviest).toEqual({ process: "B", peak: 14 * GiB, asked: 24 * GiB });
  // 3 cores for 30 s + 9 for 30 s + 6 for 30 s = 540 core-seconds.
  expect(f.coreHours).toBeCloseTo(540 / 3600, 5);
  expect(f.longest).toEqual({ process: "A", ms: 60_000 });
});

it("reserved memory over the limit is one span", () => {
  expect(overLimit(SERIES, { cores: 20, memoryBytes: 32 * GiB })).toEqual([{ from_ms: 30_000, to_ms: 60_000 }]);
  expect(overLimit(SERIES, null)).toEqual([]);
});

it("a moment says what ran and what was held", () => {
  expect(at(SERIES, TIMELINE, 45_000)).toEqual({
    cores: { used: 9, reserved: 12 }, memory: { reserved: 40 * GiB }, steps: ["A", "B"],
  });
  expect(at(SERIES, TIMELINE, 75_000).steps).toEqual(["B"]);
});

it("usage of an open run reaches its last recorded moment, and an open bar is running", () => {
  const open: TimelineData = { ...TIMELINE, open: true, lanes: [{ ...TIMELINE.lanes[1], bars: [{ ...TIMELINE.lanes[1].bars[0], end_ms: null }] }] };
  expect(at({ ...SERIES, open: true }, open, 200_000).steps).toEqual(["B"]);
});

it("an empty series has no figures", () => {
  expect(figures({ curves: [], from_ms: 0, to_ms: 0, open: false }, [])).toEqual({ peakCores: 0, heaviest: null, coreHours: 0, longest: null });
});
