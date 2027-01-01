import type { components } from "../../api/schema";
import { get as fromWiener } from "../../wiener/api/client";
import type { ProcessRow, TimelineData } from "./model";

type Machine = components["schemas"]["Machine"];
type Point = { at_ms: number; value: number };
export type Curve = { name: string; unit: string; points: Point[] };
export type Series = { curves: Curve[]; from_ms: number; to_ms: number; open: boolean };
/** What the run's place has, to draw its limit against; none for a place Comeni does not measure. */
export type Limits = { cores: number; memoryBytes: number } | null;

const GiB = 2 ** 30;

/** **What a run reserved and used over its life**: one query for the run page and Home. */
export function seriesQuery(runId: string, live: boolean) {
  return {
    queryKey: ["series", runId],
    queryFn: () => fromWiener<Series>(`/api/runs/${runId}/series`),
    refetchInterval: live ? 5_000 : (false as const),
  };
}

function curveOf(series: Series | undefined, name: string): Point[] {
  return series?.curves?.find((c) => c.name === name)?.points ?? [];
}

/** The last value of a named curve, or 0. */
export function lastOf(series: Series | undefined, name: string): number {
  const pts = curveOf(series, name);
  return pts.length ? pts[pts.length - 1].value : 0;
}

/** A step curve's value at `t`: the last point at or before it. */
export function valueAt(points: Point[], t: number): number {
  let value = 0;
  for (const p of points) {
    if (p.at_ms > t) break;
    value = p.value;
  }
  return value;
}

/** **A run is drawn against its own place** (audit finding 12): this computer's cores and memory
 *  for a run here; nothing for AWS Batch or another place, whose size Comeni does not know. */
export function limitsOf(here: boolean, machine: Machine | undefined): Limits {
  return here && machine ? { cores: machine.cpus, memoryBytes: machine.memory_gb * GiB } : null;
}

/** **The run's figures**: the most cores used at once, the step that used the most memory (one
 *  step's own peak; peaks of different steps are never summed, as `wiener_core.series` holds),
 *  the core-hours used, and the longest step. */
export function figures(series: Series, rows: ProcessRow[]) {
  const used = curveOf(series, "cpu used");
  const peakCores = used.reduce((top, p) => Math.max(top, p.value), 0);
  let coreSeconds = 0;
  for (let i = 1; i < used.length; i += 1) coreSeconds += used[i - 1].value * ((used[i].at_ms - used[i - 1].at_ms) / 1000);
  const byPeak = rows.filter((r) => r.memory_peak_bytes).sort((x, y) => (y.memory_peak_bytes ?? 0) - (x.memory_peak_bytes ?? 0))[0];
  const byTime = rows.filter((r) => r.realtime_ms).sort((x, y) => (y.realtime_ms ?? 0) - (x.realtime_ms ?? 0))[0];
  return {
    peakCores,
    heaviest: byPeak ? { process: byPeak.process, peak: byPeak.memory_peak_bytes ?? 0, asked: byPeak.memory_asked_bytes ?? 0 } : null,
    coreHours: coreSeconds / 3600,
    longest: byTime ? { process: byTime.process, ms: byTime.realtime_ms ?? 0 } : null,
  };
}

/** The spans where the memory the run reserved went over its place's. */
export function overLimit(series: Series, limits: Limits): { from_ms: number; to_ms: number }[] {
  if (!limits) return [];
  const points = curveOf(series, "memory reserved");
  const spans: { from_ms: number; to_ms: number }[] = [];
  points.forEach((p, i) => {
    const end = points[i + 1]?.at_ms ?? series.to_ms;
    if (p.value <= limits.memoryBytes || end <= p.at_ms) return;
    const last = spans[spans.length - 1];
    if (last && last.to_ms === p.at_ms) last.to_ms = end;
    else spans.push({ from_ms: p.at_ms, to_ms: end });
  });
  return spans;
}

/** **The run at one moment**: cores used and reserved, memory reserved, and the steps running. */
export function at(series: Series, timeline: TimelineData, t: number) {
  const steps = (timeline.lanes ?? [])
    .filter((lane) => lane.bars.some((b) => b.start_ms <= t && (b.end_ms == null || t < b.end_ms)))
    .map((lane) => lane.process);
  return {
    cores: { used: valueAt(curveOf(series, "cpu used"), t), reserved: valueAt(curveOf(series, "cpu reserved"), t) },
    memory: { reserved: valueAt(curveOf(series, "memory reserved"), t) },
    steps,
  };
}
