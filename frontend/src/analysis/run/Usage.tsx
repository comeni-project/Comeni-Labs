import { useQuery } from "@tanstack/react-query";
import { useState, type MouseEvent, type ReactNode } from "react";

import { get } from "../../api/client";
import type { components } from "../../api/schema";
import { bytes } from "../../format";
import { Panel } from "../../ui/Panel";
import { get as fromWiener } from "../../wiener/api/client";
import type { ProcessRow, Task, TimelineData } from "./model";
import { seconds } from "./units";
import { at, figures, limitsOf, overLimit, seriesQuery, type Limits, type Series } from "./usage";

type Machine = components["schemas"]["Machine"];
type Point = { at_ms: number; value: number };

const CHART_H = 52;
const LABEL_W = 132;

/** **What it used** (board row 01): the run's figures, then one time axis for a bar per attempt of
 *  each step, the cores and the memory, against the run's own place. Pointing at a moment lights
 *  the steps running then and gives their numbers. Memory draws what was reserved and each
 *  attempt's own peak, never peaks summed across steps (`wiener_core.series`). */
export function Usage({ runId, live, here, rows, nameOf, order }: {
  runId: string; live: boolean; here: boolean; rows: ProcessRow[];
  nameOf: (process: string) => string;
  /** The pipeline's steps by process, in the order they run. */
  order: string[];
}) {
  const series = useQuery(seriesQuery(runId, live));
  const timeline = useQuery({
    queryKey: ["timeline", runId],
    queryFn: () => fromWiener<TimelineData>(`/api/runs/${runId}/timeline`),
    refetchInterval: live ? 5_000 : false,
  });
  const tasks = useQuery({
    queryKey: ["usage-tasks", runId],
    queryFn: () => fromWiener<{ tasks: Task[] }>(`/api/runs/${runId}/tasks?limit=500`),
    refetchInterval: live ? 5_000 : false,
  });
  const machine = useQuery({ queryKey: ["machine"], queryFn: () => get<Machine>("/data/machine"), retry: false });
  const [x, setX] = useState<number | null>(null);

  const s = series.data, t = timeline.data;
  const title = live ? "Now" : "What it used";
  if (!s || !t) return <Panel title={title}><p className="m-0 px-5 pb-4 text-[12.5px] text-ink-3">Reading what the run used…</p></Panel>;
  if (!(s.curves ?? []).some((c) => c.name === "cpu reserved")) {
    return (
      <Panel title={title}>
        <p className="m-0 px-5 pb-4 text-[12.5px] text-ink-3">
          {live ? "No step has started yet." : "This run recorded no use of its place."}
        </p>
      </Panel>
    );
  }
  const limits = limitsOf(here, machine.data);
  const from = s.from_ms, to = Math.max(s.to_ms, t.to_ms, from + 1), span = to - from;
  const pct = (ms: number) => ((ms - from) / span) * 100;
  const f = figures(s, rows);
  const byTask = new Map((tasks.data?.tasks ?? []).map((task) => [task.task_id, task]));
  const lanes = [...(t.lanes ?? [])].filter((l) => l.bars.length > 0)
    .sort((a, b) => rank(order, a.process) - rank(order, b.process));
  const moment = x === null ? null : from + x * span;
  const now = moment === null ? null : at(s, t, moment);
  const running = new Set(now?.steps ?? []);
  // Each running step's own peak memory at this moment, from the attempt covering it.
  const peaksNow = moment === null ? [] : lanes.flatMap((lane) => lane.bars
    .filter((b) => b.start_ms <= moment && (b.end_ms == null || moment < b.end_ms))
    .map((b) => ({ step: nameOf(lane.process), peak: byTask.get(b.task_id)?.peak_rss_bytes ?? null })));
  const move = (e: MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setX(Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)));
  };

  return (
    <Panel title={title} actions={<Legend limits={limits} />}>
      <div className="flex flex-col gap-3 px-5 pb-4 min-w-0">
        <ul aria-label="What it used, in figures" className="list-none m-0 p-0 grid grid-cols-2 xl:grid-cols-4 gap-4">
          <Figure label="Most cores used at once" value={cores(f.peakCores)} of={limits ? `of ${limits.cores}` : ""} />
          <Figure label="Most memory one step used" value={f.heaviest ? bytes(f.heaviest.peak) : "—"}
                  of={f.heaviest ? `of ${bytes(f.heaviest.asked)} asked` : ""} detail={f.heaviest ? nameOf(f.heaviest.process) : ""} />
          <Figure label="Core-hours used" value={f.coreHours.toFixed(1)} />
          <Figure label="Longest step" value={f.longest ? seconds(f.longest.ms) : "—"} detail={f.longest ? nameOf(f.longest.process) : ""} />
        </ul>
        <div className="relative flex flex-col pt-2 border-t border-line-soft">
          <Grid span={span} />
          {lanes.map((lane) => {
            const last = lane.bars.reduce((a, b) => ((b.end_ms ?? to) > (a.end_ms ?? to) ? b : a), lane.bars[0]);
            const first = lane.bars.reduce((a, b) => (b.start_ms < a.start_ms ? b : a), lane.bars[0]);
            const task = byTask.get(last.task_id);
            const label = task ? `${seconds(task.realtime_ms)} · ${bytes(task.peak_rss_bytes)}` : "";
            const late = pct(last.end_ms ?? to) > 78;
            return (
              <div key={lane.process} data-testid="usage-step" data-step={nameOf(lane.process)}
                   className="grid items-center gap-[6px] h-[21px] border-t border-line-soft first:border-t-0"
                   style={{ gridTemplateColumns: `${LABEL_W - 6}px minmax(0,1fr)` }}>
                <span className="text-[11.5px] text-ink-2 truncate">{nameOf(lane.process)}</span>
                <div className="relative h-[21px]">
                  {lane.bars.map((b) => (
                    <span key={`${b.task_id}:${b.attempt}`} className="absolute top-[7px] h-[8px] rounded-xs transition-opacity"
                          style={{ left: `${pct(b.start_ms)}%`, width: `calc(${pct(b.end_ms ?? to) - pct(b.start_ms)}% - 2px)`,
                                   background: b.status === "FAILED" ? "var(--needs-you)" : "var(--data)",
                                   opacity: now && !running.has(lane.process) ? 0.25 : 1 }} />
                  ))}
                  {label && (
                    <span className="absolute top-[3px] font-data text-[10.5px] text-ink-2 whitespace-nowrap"
                          style={late ? { right: `calc(${100 - pct(first.start_ms)}% + 6px)` } : { left: `calc(${pct(last.end_ms ?? to)}% + 6px)` }}>
                      {label}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
          <div className="h-3" />
          <Chart label="Cores" top={Math.max(limits?.cores ?? 0, peak(curve(s, "cpu reserved")), 1)} unit="cores"
                 limit={limits?.cores} from={from} span={span}
                 reserved={curve(s, "cpu reserved")} used={curve(s, "cpu used")} />
          <div className="h-4" />
          <Chart label="Memory, GB" top={Math.max(limits?.memoryBytes ?? 0, peak(curve(s, "memory reserved")), 1)} unit="GB"
                 limit={limits?.memoryBytes} from={from} span={span} scale={2 ** 30}
                 reserved={curve(s, "memory reserved")} over={overLimit(s, limits)}
                 peaks={lanes.flatMap((l) => l.bars.map((b) => ({ from: b.start_ms, to: b.end_ms ?? to, value: byTask.get(b.task_id)?.peak_rss_bytes ?? 0 })))} />
          <div data-testid="usage-plot" onMouseMove={move} onMouseLeave={() => setX(null)}
               className="absolute top-0 bottom-0 right-0 cursor-crosshair" style={{ left: LABEL_W }}>
            {x !== null && <span className="absolute top-0 bottom-0 w-px bg-ink opacity-50 pointer-events-none" style={{ left: `${x * 100}%` }} />}
            {now && moment !== null && (
              <div role="tooltip" className="absolute top-1 w-[236px] p-3 rounded-control bg-surface border border-line shadow-lg flex flex-col gap-1 text-[12px] pointer-events-none z-10"
                   style={x! > 0.62 ? { left: `calc(${x! * 100}% - 248px)` } : { left: `calc(${x! * 100}% + 12px)` }}>
                <span className="font-data text-[11.5px] text-ink-3">{seconds(moment - from)} into the run</span>
                <b className="text-[13px] text-ink">{now.steps.length ? now.steps.map(nameOf).join(", ") : "Between steps"}</b>
                <span className="grid grid-cols-[56px_1fr_1fr] gap-x-2 gap-y-[2px] tabular-nums">
                  <span /><span className="text-ink-3">used</span><span className="text-ink-3">reserved</span>
                  <span className="text-ink-3">Cores</span><b>{cores(now.cores.used)}</b><span>{cores(now.cores.reserved)}</span>
                  <span className="text-ink-3">Memory</span><span className="text-ink-3">—</span><span>{bytes(now.memory.reserved)}</span>
                </span>
                {peaksNow.some((p) => p.peak) && (
                  <span className="flex flex-col pt-1 border-t border-line-soft">
                    <span className="text-ink-3">Peak memory, each step</span>
                    {peaksNow.filter((p) => p.peak).map((p, i) => (
                      <span key={i} className="flex justify-between gap-2"><span className="truncate">{p.step}</span><b className="tabular-nums">{bytes(p.peak)}</b></span>
                    ))}
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
        <Axis span={span} />
      </div>
    </Panel>
  );
}

function rank(order: string[], process: string): number {
  const i = order.indexOf(process);
  return i < 0 ? order.length : i;
}

function curve(s: Series, name: string): Point[] {
  return (s.curves ?? []).find((c) => c.name === name)?.points ?? [];
}

function peak(points: Point[]): number {
  return points.reduce((top, p) => Math.max(top, p.value), 0);
}

function cores(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

/** A step curve as an SVG path over a 1000-wide box. */
function stepPath(points: Point[], from: number, span: number, top: number, closed: boolean): string {
  if (!points.length) return "";
  const x = (ms: number) => (((ms - from) / span) * 1000).toFixed(1);
  const y = (v: number) => (CHART_H - (Math.min(v, top) / top) * CHART_H).toFixed(1);
  let d = `M${x(points[0].at_ms)},${closed ? CHART_H : y(points[0].value)}${closed ? ` V${y(points[0].value)}` : ""}`;
  for (const p of points.slice(1)) d += ` H${x(p.at_ms)} V${y(p.value)}`;
  return closed ? `${d} V${CHART_H} Z` : d;
}

function Chart({ label, top, unit, limit, from, span, reserved, used, peaks, over, scale = 1 }: {
  label: string; top: number; unit: string; limit?: number; from: number; span: number; scale?: number;
  reserved: Point[]; used?: Point[];
  /** Each attempt's own peak over its run: marks, never summed. */
  peaks?: { from: number; to: number; value: number }[];
  over?: { from_ms: number; to_ms: number }[];
}) {
  const ticks = [0, top / 2, top];
  const y = (v: number) => CHART_H - (Math.min(v, top) / top) * CHART_H;
  const x = (ms: number) => ((ms - from) / span) * 1000;
  const limitY = limit ? y(limit) : null;
  return (
    <div className="grid items-start gap-[6px]" style={{ gridTemplateColumns: `${LABEL_W - 40}px 28px minmax(0,1fr)` }}>
      <span className="text-[12px] font-semibold text-ink pt-[2px]">{label}</span>
      <span className="relative" style={{ height: CHART_H }}>
        {ticks.map((v) => (
          <span key={v} className="absolute right-0 font-data text-[10px] text-ink-3" style={{ top: y(v) - 6 }}>{Math.round(v / scale)}</span>
        ))}
      </span>
      <div className="relative" style={{ height: CHART_H }}>
        <svg viewBox={`0 0 1000 ${CHART_H}`} width="100%" height={CHART_H} preserveAspectRatio="none" role="img"
             aria-label={`${label}, reserved${used ? " and used" : " and each step's peak"}, over the run`} className="block overflow-visible">
          {ticks.map((v) => <line key={v} x1="0" x2="1000" y1={y(v)} y2={y(v)} stroke="var(--line-soft)" strokeWidth="1" vectorEffect="non-scaling-stroke" />)}
          {limitY !== null && over?.map((o) => (
            <rect key={o.from_ms} x={x(o.from_ms)} y="0" width={x(o.to_ms) - x(o.from_ms)} height={limitY} fill="var(--needs-you)" opacity="0.16" />
          ))}
          {used && <path d={stepPath(used, from, span, top, true)} fill="var(--data)" opacity="0.12" />}
          <path d={stepPath(reserved, from, span, top, false)} fill="none" stroke="var(--data-context)" strokeWidth="1.25" vectorEffect="non-scaling-stroke" />
          {used && <path d={stepPath(used, from, span, top, false)} fill="none" stroke="var(--data)" strokeWidth="2" vectorEffect="non-scaling-stroke" />}
          {peaks?.filter((p) => p.value > 0).map((p, i) => (
            <line key={i} x1={x(p.from)} x2={x(p.to)} y1={y(p.value)} y2={y(p.value)} stroke="var(--data)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
          ))}
          {limitY !== null && <line x1="0" x2="1000" y1={limitY} y2={limitY} stroke="var(--ink-3)" strokeWidth="1.5" strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />}
        </svg>
        {limit && limitY !== null && (
          <span className="absolute right-0 px-1 bg-surface text-[10.5px] text-ink-2" style={{ top: limitY - 15 }}>
            this computer, {Math.round(limit / scale)} {unit}
          </span>
        )}
      </div>
    </div>
  );
}

function Grid({ span }: { span: number }) {
  return (
    <div aria-hidden className="absolute top-0 bottom-0 right-0 pointer-events-none" style={{ left: LABEL_W }}>
      {minutes(span).slice(1).map((m) => (
        <span key={m} className="absolute top-0 bottom-0 w-px bg-line-soft" style={{ left: `${((m * 60_000) / span) * 100}%` }} />
      ))}
    </div>
  );
}

function Axis({ span }: { span: number }) {
  return (
    <div className="relative h-[14px]" style={{ marginLeft: LABEL_W }} aria-hidden>
      {minutes(span).map((m) => (
        <span key={m} className="absolute -translate-x-1/2 whitespace-nowrap font-data text-[10.5px] text-ink-3"
              style={{ left: `${((m * 60_000) / span) * 100}%` }}>{m} min</span>
      ))}
    </div>
  );
}

/** Round minute ticks, about five across the run. */
function minutes(span: number): number[] {
  const total = span / 60_000;
  const step = [1, 2, 5, 10, 15, 30, 60, 120, 240].find((s) => total / s <= 6) ?? 480;
  const out: number[] = [];
  for (let m = 0; m <= total; m += step) out.push(m);
  return out;
}

function Figure({ label, value, of = "", detail = "" }: { label: string; value: string; of?: string; detail?: string }) {
  return (
    <li className="flex flex-col gap-[2px] min-w-0 pr-4 border-r border-line-soft last:border-r-0">
      <span className="text-[11.5px] text-ink-3">{label}</span>
      <span className="text-[17px] font-semibold text-ink tabular-nums">{value}{of && <span className="ml-1 text-[12px] font-normal text-ink-3">{of}</span>}</span>
      {detail && <span className="text-[11.5px] text-ink-2 truncate" title={detail}>{detail}</span>}
    </li>
  );
}

function Legend({ limits }: { limits: Limits }) {
  const key = (swatch: ReactNode, text: string) => <span className="flex items-center gap-[5px]">{swatch}{text}</span>;
  return (
    <span className="flex gap-[14px] text-[11.5px] text-ink-2">
      {key(<span className="w-[14px] h-[2px] bg-[var(--data)]" />, "used")}
      {key(<span className="w-[14px] border-t-[1.25px] border-[var(--data-context)]" />, "reserved")}
      {limits && key(<span className="w-[14px] border-t-[1.5px] border-dashed border-ink-3" />, "this computer")}
    </span>
  );
}

