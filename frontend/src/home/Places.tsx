import { useQueries, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";

import { analysisAddress } from "../app/address";
import { lastOf, seriesQuery } from "../analysis/run/Overview";
import { graphQuery } from "../analysis/run/useRuns";
import { GiB, bytes, sizeParts, usedOf } from "../format";
import { Spark } from "../ui/Spark";
import type { WienerKinds } from "../wiener/kinds";
import { type Dot, type Place, inQueue } from "./places";
import { type Draft, standing } from "./progress";
import { StandingBar } from "./StandingBar";
import { useMachine } from "./useMachine";

const SHOWN = 3;

/** **Every place a run can go, in one strip** (mix H): each drawn alike, a dot, its name and its
 *  runs in words. Hover, click or focus opens its card; Esc closes it. Past three places the rest
 *  wait behind *+N more*, their dots still showing, so a place that can't be used is never hidden. */
export function Places({ places, drafts, kinds, away, worker }: {
  places: Place[]; drafts: Draft[]; kinds: WienerKinds | undefined; away: boolean;
  /** Whether a worker is here to start queued runs; `null` when that cannot be said. */
  worker: boolean | null;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [held, setHeld] = useState(false);
  const [all, setAll] = useState(false);
  const strip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(null); setHeld(false); } };
    const away = (e: MouseEvent) => { if (!strip.current?.contains(e.target as Node)) { setOpen(null); setHeld(false); } };
    window.addEventListener("keydown", close);
    window.addEventListener("mousedown", away);
    return () => { window.removeEventListener("keydown", close); window.removeEventListener("mousedown", away); };
  }, [open]);

  if (away) {
    return (
      <p className="m-0 px-4 py-3 rounded-panel border border-line bg-surface text-[13px] text-ink-3">
        The run service did not answer, so where runs go is not shown.
      </p>
    );
  }
  const shown = all ? places : places.slice(0, SHOWN);
  const more = places.slice(shown.length);
  return (
    <div ref={strip} role="group" aria-label="Places to run"
         className="relative flex flex-wrap items-stretch min-h-[44px] rounded-panel border border-line bg-surface max-md:flex-nowrap
                    max-md:overflow-x-auto max-md:border-0 max-md:bg-transparent max-md:gap-2">
      {shown.map((p) => (
        <div key={p.name} className="relative flex" onMouseEnter={() => !held && setOpen(p.name)}
             onMouseLeave={() => !held && setOpen(null)}>
          <button type="button" aria-expanded={open === p.name} aria-controls={`place-${p.name}`}
                  onClick={() => { const on = !(open === p.name && held); setOpen(on ? p.name : null); setHeld(on); }}
                  onFocus={() => setOpen(p.name)}
                  className={`flex items-center gap-[9px] px-4 min-h-[44px] border-0 border-r border-line bg-transparent text-left
                              cursor-pointer whitespace-nowrap hover:bg-surface-2 focus-visible:outline-none
                              focus-visible:shadow-[var(--ring)] max-md:rounded-full max-md:border max-md:bg-surface
                              ${open === p.name ? "bg-surface-2" : ""}`}>
            <PlaceDot dot={p.dot} />
            <span className="text-[13px] font-semibold text-ink">{p.label}</span>
            <span className="text-[12.5px] text-ink-3">{p.words}</span>
            <span aria-hidden className="text-[10px] text-ink-3 max-md:hidden">{open === p.name ? "▴" : "▾"}</span>
          </button>
          {open === p.name && <PlaceCard place={p} drafts={drafts} kinds={kinds} />}
        </div>
      ))}
      {worker === false && places.some((p) => p.waiting.length > 0) && (
        <p role="status" className="m-0 flex items-center gap-2 px-4 min-h-[44px] text-[12.5px] text-needs-you-ink">
          <PlaceDot dot="down" />No worker is running. Runs wait until one starts.
        </p>
      )}
      {more.length > 0 && (
        <button type="button" onClick={() => setAll(true)}
                className="flex items-center gap-[7px] px-4 min-h-[44px] border-0 border-r border-line bg-transparent text-[12.5px]
                           text-ink-2 cursor-pointer hover:bg-surface-2 whitespace-nowrap">
          {more.map((p) => <PlaceDot key={p.name} dot={p.dot} />)}
          +{more.length} more
        </button>
      )}
    </div>
  );
}

const DOT: Record<Dot, string> = {
  run: "bg-now-mid", queue: "border-[1.5px] border-now-mid", idle: "bg-ink-3 opacity-60", down: "bg-needs-you",
};
const DOT_WORDS: Record<Dot, string> = {
  run: "running", queue: "runs waiting", idle: "idle", down: "can't be used",
};

function PlaceDot({ dot }: { dot: Dot }) {
  return <span role="img" aria-label={DOT_WORDS[dot]} className={`w-[8px] h-[8px] shrink-0 rounded-full box-border ${DOT[dot]}`} />;
}

/** **A place's card**: the same layout for every place. This computer adds the machine's own
 *  numbers; every place shows what its live runs hold and how many of their steps run now. */
function PlaceCard({ place, drafts, kinds }: { place: Place; drafts: Draft[]; kinds: WienerKinds | undefined }) {
  const going = [...place.live, ...place.waiting];
  const graphs = useQueries({ queries: going.map((r) => graphQuery(r.id, true)) });
  const nodesOf = (i: number) => graphs[i]?.data?.nodes;
  const steps = graphs.reduce((n, g) => n + (g.data?.nodes ?? []).filter((s) => s.running > 0).length, 0);
  const byDigest = new Map(drafts.filter((d) => d.run_identity).map((d) => [d.run_identity!, d]));
  return (
    <div id={`place-${place.name}`} role="dialog" aria-label={place.label}
         className="absolute left-0 top-full mt-2 z-20 w-[420px] max-w-[calc(100vw-32px)] flex flex-col gap-3 p-4 rounded-panel
                    border border-line-2 bg-surface shadow-e3">
      <div className="flex items-baseline justify-between gap-3">
        <span className="flex items-center gap-[7px] text-[14px] font-semibold text-ink">
          <PlaceDot dot={place.dot} />{place.label}
        </span>
        {place.detail && <span className="text-[12px] text-ink-3 truncate">{place.detail}</span>}
      </div>
      {place.here ? <MachineNow /> : place.live[0] && <RunUse runId={place.live[0].id} />}
      {going.length > 0 && (
        <span className="text-[12.5px] text-ink-2">
          {steps} {steps === 1 ? "step" : "steps"} running now
        </span>
      )}
      <div className="h-px bg-line-soft" />
      {going.length ? (
        <ul className="list-none m-0 p-0 flex flex-col gap-3">
          {going.map((r, i) => {
            // Not an analysis's run: a Forge test, which names a tool, and Home never shows one.
            const d = r.run_identity ? byDigest.get(r.run_identity) : undefined;
            const queued = place.waiting.indexOf(r);
            const waits = { parts: { done: 0, now: 0, ask: 0, failed: 0, todo: d?.steps || 1 }, words: inQueue(queued + 1) };
            const s = queued >= 0 ? waits : d ? standing(d, r, nodesOf(i), kinds) : undefined;
            return (
              <li key={r.id} className="flex flex-col gap-[6px]">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-[13px] font-semibold text-ink truncate">{d ? d.name || "Untitled" : "A tool test"}</span>
                  <Link to={d ? analysisAddress(d.id, "run", r.id) : `/runs/${r.id}`}
                        className="shrink-0 px-[9px] py-[3px] rounded-control border border-line-2 text-[12px] text-ink no-underline
                                   hover:bg-hover">
                    Watch
                  </Link>
                </div>
                {s && <StandingBar parts={s.parts} words={s.words} />}
                {s && <span className="text-[12px] text-ink-2">{s.words}</span>}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="m-0 text-[12.5px] text-ink-3">Nothing runs here now.</p>
      )}
    </div>
  );
}

/** This computer now: CPU, memory and disk as rings, and the last ten minutes as this page saw them. */
function MachineNow() {
  const { now, history } = useMachine();
  if (!now) return <p className="m-0 text-[12.5px] text-ink-3">This computer did not say how busy it is.</p>;
  const used = Math.max(0, now.memory_gb - now.memory_free_gb);
  const from = history[0]?.at_ms ?? Date.now();
  const span = Math.max(1, (history.at(-1)?.at_ms ?? from) - from);
  // Low when under a tenth of the disk is free, the share the ring draws.
  const low = now.disk_free_gb < now.disk_gb / 10;
  return (
    <>
      <div className="flex flex-wrap gap-4">
        <Ring label="CPU" share={now.busy / (now.cpus || 1)} value={`${Math.round(now.busy)} of ${now.cpus} cores`} />
        <Ring label="Memory" share={used / (now.memory_gb || 1)} value={usedOf(used * GiB, now.memory_gb * GiB)} />
        <Ring label="Disk" share={1 - now.disk_free_gb / (now.disk_gb || 1)} low={low}
              value={`${bytes(now.disk_free_gb * GiB)} free${low ? ", running low" : ""}`} />
      </div>
      {history.length > 1 && (
        <div className="flex flex-col gap-1">
          <span className="text-[12px] text-ink-3">CPU · last {Math.max(1, Math.round(span / 60_000))} min</span>
          <Spark points={history.map((s) => ({ at_ms: s.at_ms, value: s.cpu }))} from={from} span={span} top={now.cpus || 1} />
          <span className="text-[12px] text-ink-3">Memory</span>
          <Spark points={history.map((s) => ({ at_ms: s.at_ms, value: s.memory }))} from={from} span={span} top={now.memory_gb || 1} />
        </div>
      )}
    </>
  );
}

/** What a run on a remote place holds now, from its own series: Wiener does not ask the place. */
function RunUse({ runId }: { runId: string }) {
  const series = useQuery(seriesQuery(runId, true)).data;
  if (!series) return null;
  const cores = lastOf(series, "cpu reserved");
  const memory = lastOf(series, "memory reserved");
  const pts = series.curves.find((c) => c.name === "cpu reserved")?.points ?? [];
  const span = Math.max(1, (series.open ? Date.now() : series.to_ms) - series.from_ms);
  return (
    <>
      <div className="flex flex-wrap gap-4">
        <Count label="CPUs" value={String(Math.round(cores))} sub="held by your runs" />
        <Count label="Memory" value={sizeParts(memory)[0]} sub={`${sizeParts(memory)[1]} held by your runs`} />
      </div>
      {pts.length > 1 && (
        <div className="flex flex-col gap-1">
          <span className="text-[12px] text-ink-3">CPUs your runs held</span>
          <Spark points={pts} from={series.from_ms} span={span} top={Math.max(1, ...pts.map((p) => p.value))} />
        </div>
      )}
    </>
  );
}

function Ring({ label, share, value, low = false }: { label: string; share: number; value: string; low?: boolean }) {
  const r = 18, c = 2 * Math.PI * r;
  const pct = Math.round(Math.min(1, Math.max(0, share)) * 100);
  return (
    <div role="meter" aria-label={label} aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}
         className="flex items-center gap-2">
      <svg aria-hidden width="44" height="44" viewBox="0 0 44 44">
        <circle cx="22" cy="22" r={r} fill="none" strokeWidth="4" stroke="var(--line)" />
        <circle cx="22" cy="22" r={r} fill="none" strokeWidth="4" strokeLinecap="round"
                stroke={low ? "var(--measured)" : "var(--now-mid)"} strokeDasharray={`${(c * pct) / 100} ${c}`}
                transform="rotate(-90 22 22)" />
        <text x="22" y="26" textAnchor="middle" fontSize="10.5" fontWeight="600" fill="var(--ink)">
          {pct}%
        </text>
      </svg>
      <div className="flex flex-col">
        <span className="text-[11.5px] text-ink-3">{label}</span>
        <span className="text-[12.5px] text-ink tabular-nums">{value}</span>
      </div>
    </div>
  );
}

function Count({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className={`w-11 h-11 rounded-full border-[1.5px] border-line-2 flex items-center justify-center text-[13px]
                       font-semibold text-ink tabular-nums`}>{value}</span>
      <div className="flex flex-col">
        <span className="text-[11.5px] text-ink-3">{label}</span>
        <span className="text-[12.5px] text-ink">{sub}</span>
      </div>
    </div>
  );
}
