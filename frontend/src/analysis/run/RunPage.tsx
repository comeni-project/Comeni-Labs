import { Link, NavLink, useParams } from "react-router";

import { useAnalysis } from "../../app/AnalysisFrame";
import { RailControls } from "../../app/rail/RailContext";
import { useTitle } from "../../app/useTitle";
import { Failed, Loading } from "../../ui/States";
import { Cancel } from "./Cancel";
import { ConsolePage } from "./ConsolePage";
import { useRunners } from "./RunOn";
import { DeleteRun } from "./DeleteRun";
import { elapsed } from "./elapsed";
import { hasEnded, phaseOf, useWienerKinds, wordsOf, type WienerKinds } from "../../wiener/kinds";
import { lookOf } from "../../ui/tones";
import type { RunRow } from "./model";
import { Outputs } from "./Outputs";
import { Overview } from "./Overview";
import { Send } from "./Send";
import { Steps } from "./Steps";
import { useAnalysisRuns, useRun, useRunData } from "./useRuns";

const SUBS = new Set(["steps", "outputs", "console"]);

/** Run (#511), at `/a/:draft/run[/:id[/:sub]]`: the analysis's runs, in its frame. Without a run
 *  open, the page that sends a new one; each run is in the rail. */
export function RunPage() {
  const { draftId } = useAnalysis();
  const { id, sub } = useParams();
  const runs = useAnalysisRuns(draftId);
  const base = `/a/${encodeURIComponent(draftId)}/run`;
  const rail = <RunsRail base={base} runs={runs.list} open={id} />;

  // **Run opens a new run** (#511): past runs are one click away in the rail.
  if (!id) {
    if (runs.loading) return <Loading what="the runs" />;
    return <>{rail}<Send draftId={draftId} kept={!!runs.row?.kept && !runs.row.changed_since_kept} /></>;
  }
  const n = runs.list.find(({ run }) => run.id === id)?.n;
  return <>{rail}<RunView key={id} draftId={draftId} runId={id} n={n}
                          sub={sub && SUBS.has(sub) ? sub : undefined} base={`${base}/${encodeURIComponent(id)}`} /></>;
}

/** *Runs of this analysis*, in the rail: each with its state, and a new one. */
/** A place's label and what it is, by name, from Wiener's list: a removed place keeps its row, so
 *  its runs keep their label (keys and one source). */
function useRunnerNames() {
  const page = useRunners().data;
  const find = (name: string) => page?.runners?.find((r) => r.name === name);
  const removed = (name: string) => page?.removed?.find((r) => r.name === name);
  /** A run with no runner, or Wiener's default place (this computer), ran here. Until the list has
   *  answered nothing says otherwise, so a place's raw name never shows in its stead. */
  const here = (name?: string | null) => !name || !page || name === page.default;
  return {
    here,
    labelOf: (name: string) => (here(name) ? "this computer" : find(name)?.label ?? removed(name)?.label ?? name),
    kindOf: (name: string) => (here(name) ? "" : find(name)?.detail ?? ""),
  };
}

function RunsRail({ base, runs, open }: { base: string; runs: { run: RunRow; n: number }[]; open?: string }) {
  const { here, labelOf } = useRunnerNames();
  const kinds = useWienerKinds().data;
  return (
    <RailControls label="Runs of this analysis">
      <ul aria-label="Runs of this analysis" className="list-none m-0 p-0 flex flex-col">
        {runs.map(({ run, n }) => (
          <li key={run.id}>
            <NavLink to={`${base}/${encodeURIComponent(run.id)}`} aria-current={run.id === open ? "page" : undefined}
                     className={`flex items-center gap-2 px-[10px] py-[6px] rounded-control text-[13px] no-underline
                                 ${run.id === open ? "bg-now-soft text-now-ink font-semibold" : "text-ink-2 hover:bg-surface-2"}`}>
              <span aria-hidden className="w-[7px] h-[7px] rounded-full shrink-0" style={{ background: lookOf(phaseOf(kinds, run.phase)).colour }} />
              Run {n}
              <span className="ml-auto text-[11.5px] font-normal text-ink-3 text-right">
                {!here(run.runner) ? `${labelOf(run.runner!)} · ` : ""}{whenOf(run, kinds)}
              </span>
            </NavLink>
          </li>
        ))}
        <li>
          <Link to={`${base}?new`} className="flex items-center px-[10px] py-[6px] text-[13px] text-now-ink no-underline hover:underline">
            + New run
          </Link>
        </li>
      </ul>
    </RailControls>
  );
}

/** *now*, *failed · 12:40*, *done · yesterday*. */
function whenOf(run: RunRow, kinds: WienerKinds | undefined): string {
  if (!hasEnded(kinds, run.phase)) return "now";
  const at = new Date(run.ended_at ?? run.submitted_at);
  const today = new Date();
  const day = at.toDateString() === today.toDateString() ? at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : at.toDateString() === new Date(today.getTime() - 86_400_000).toDateString() ? "yesterday"
    : at.toLocaleDateString([], { day: "numeric", month: "short" });
  return `${wordsOf(kinds, run.phase).toLowerCase()} · ${day}`;
}

function RunView({ draftId, runId, n, sub, base }: {
  draftId: string; runId: string; n?: number; sub?: string; base: string;
}) {
  const run = useRun(runId);
  const title = n ? `Run ${n}` : `Run ${runId.slice(0, 8)}`;
  const { here, labelOf, kindOf } = useRunnerNames();
  const kinds = useWienerKinds().data;
  useTitle(title);
  if (run.state.isPending) return <Loading what="the run" />;
  if (run.state.isError) return <Failed error={run.state.error} />;
  const state = run.state.data;
  const now = Date.now();
  const phase = phaseOf(kinds, state.phase);
  const look = lookOf(phase);

  return (
    <div className={sub === "console" ? "h-full min-h-0 overflow-hidden" : "overflow-y-auto h-full"}>
      <div className={sub === "console" ? "page h-full min-h-0 box-border overflow-hidden" : "page min-h-full"}>
        <header className="shrink-0 flex flex-wrap items-center gap-x-3 gap-y-1">
          <h1 className="m-0 text-[22px] font-semibold tracking-[-.015em] text-ink">{title}</h1>
          <span data-testid="run-phase" className="flex items-center gap-[6px] px-2 py-[3px] rounded-control text-[12px] font-semibold"
                style={{ color: look.ink, background: `color-mix(in srgb, ${look.colour} 13%, transparent)` }}>
            <span aria-hidden className="w-[6px] h-[6px] rounded-full" style={{ background: look.colour }} />
            {phase?.words}
          </span>
          <span className="text-[13px] text-ink-2">
            {state.started_at_ms != null && `started ${new Date(state.started_at_ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · `}
            <span className="tabular-nums">{elapsed(state.started_at_ms, state.ended_at_ms, now)}</span>
            {here(state.runner) && " · this computer"}
          </span>
          {!here(state.runner) && state.runner && (
            <span data-testid="run-where" className="inline-flex items-center gap-[6px] h-[26px] px-[10px] rounded-full border border-now-line bg-now-soft text-[12.5px] font-semibold text-now-ink">
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><rect x="4" y="3" width="16" height="6" rx="1.5" /><rect x="4" y="11" width="16" height="6" rx="1.5" /><path d="M8 20h8" /></svg>
              {phase?.ended ? "Ran on" : phase?.tone === "happening" ? "Running on" : "On"} {labelOf(state.runner)}{kindOf(state.runner) ? ` · ${kindOf(state.runner)}` : ""}
            </span>
          )}
          <span className="ml-auto flex items-center gap-2">
            {/* The pipeline report with how this run went: Wiener makes it from the artifact the
                run used, so it describes what ran, not what the draft has become since. */}
            <a href={`/api/runs/${runId}/report`} target="_blank" rel="noopener"
               aria-label="Open this run's report"
               title="What ran, every choice and who made it, how each step went, what to cite; prints to PDF"
               className="px-[14px] py-[7px] rounded-button border border-line-2 bg-surface text-[13px] text-ink no-underline">
              Report
            </a>
            {!run.live && <DeleteRun runId={runId} phase={state.phase} />}
          </span>
        </header>
        {state.stopped && (
          <p role="alert" data-testid="run-stopped"
             className="m-0 px-4 py-3 rounded-panel bg-needs-you-soft text-[13px] text-needs-you-ink">
            {state.stopped.replace(/^M[A-Z]\d{4}: /, "")}.
          </p>
        )}
        <NotKept runId={runId} draftId={draftId} />
        {sub === "steps" ? <Steps draftId={draftId} runId={runId} live={run.live} />
          : sub === "outputs" ? <Outputs draftId={draftId} runId={runId} live={run.live} />
          : sub === "console" ? <ConsolePage draftId={draftId} runId={runId} phase={state.phase}
                                             remoteOn={!here(state.runner) && state.runner ? labelOf(state.runner) : undefined} />
          : <Overview draftId={draftId} runId={runId} base={base} state={state} live={run.live}
                      where={!here(state.runner) && state.runner ? labelOf(state.runner) : "this computer"}
                      stop={run.live ? <Cancel runId={runId} /> : null} />}
      </div>
    </div>
  );
}

/** A run from before 0.0.5 kept no record of its data: what is shown may not be what it read. */
function NotKept({ runId, draftId }: { runId: string; draftId: string }) {
  if (useRunData(runId, draftId).kept) return null;
  return (
    <p data-testid="data-not-kept" className="m-0 text-[12.5px] text-ink-3">
      This run kept no record of its data. The samples shown are the analysis's now.
    </p>
  );
}
