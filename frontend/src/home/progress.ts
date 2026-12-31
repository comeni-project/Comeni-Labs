import type { components } from "../api/schema";
import { belongsTo, type RunNode, type RunRow } from "../analysis/run/model";
import { phaseOf, type WienerKinds } from "../wiener/kinds";

export type Draft = components["schemas"]["DraftRow"];
export type { RunRow };
export type Stage = "done" | "now" | "look" | "failed" | "none";

/** Where each analysis stands, derived here from what the two servers already say. Neither knows
 *  the other: a run belongs to an analysis by the kept pipeline's digest (`wiener.md` §12). */

/** Each analysis's newest run, by analysis id, matched as the run page matches them. */
export function latestFor(runs: RunRow[], drafts: Draft[]): Map<string, RunRow> {
  const latest = new Map<string, RunRow>();
  for (const d of drafts) {
    for (const run of runs) {
      if (!belongsTo(run, d.id, d.run_identity)) continue;
      const seen = latest.get(d.id);
      if (!seen || run.submitted_at > seen.submitted_at) latest.set(d.id, run);
    }
  }
  return latest;
}

export function dataStage(d: Draft): Stage {
  if (!d.data) return "none";
  if (d.data.scan === "scanning") return "now";
  if (d.data.scan === "failed") return "failed";
  return d.data.checks > 0 ? "look" : "done";
}

/** **What only the person can settle** on an analysis, each reason in words with the page that
 *  settles it. Home's *Needs you* block and its *Needs you* filter both read this. */
export type Reason = { text: string; page: "data" | "build" | "run"; runId?: string; bad?: boolean };

export function needsOf(d: Draft, run: RunRow | undefined, kinds: WienerKinds | undefined): Reason[] {
  const reasons: Reason[] = [];
  if (d.data?.scan === "failed") reasons.push({ text: "The files could not be read", page: "data", bad: true });
  if (d.data?.checks) reasons.push({ text: `${d.data.checks} to check in Data`, page: "data" });
  const open = openChoices(d);
  if (open) reasons.push({ text: `${open} ${open === 1 ? "choice" : "choices"} to review in Build`, page: "build" });
  const phase = run && phaseOf(kinds, run.phase);
  if (run && phase?.tone === "wrong") reasons.push({ text: `The last run ${phase.words.toLowerCase()}`, page: "run", runId: run.id, bad: true });
  return reasons;
}

export function openChoices(d: Draft): number {
  return (d.questions ?? []).length + d.questions_not_named;
}

export function buildStage(d: Draft): Stage {
  if (d.steps === 0) return "none";
  return openChoices(d) > 0 ? "look" : "done";
}

export function runStage(run: RunRow | undefined, kinds: WienerKinds | undefined): Stage {
  const phase = run && phaseOf(kinds, run.phase);
  if (!phase) return "none";
  if (!phase.ended) return "now";
  if (phase.tone === "done") return "done";
  return phase.tone === "stopped" ? "none" : "failed";
}

/** **Where an analysis stands, as one bar and a few words** (mix H): the bar's parts count steps
 *  done, running, waiting on the person, failed and still to come, so it reads the same at 3 steps
 *  or 40. `nodes` are the latest run's steps (`/graph`), asked only for a live or failed run; the
 *  words say *step*, never *job* or *task*. */
export type Parts = { done: number; now: number; ask: number; failed: number; todo: number };
export type Standing = { parts: Parts; words: string };

export function standing(d: Draft, run: RunRow | undefined, nodes: RunNode[] | undefined,
                         kinds: WienerKinds | undefined): Standing {
  const none: Parts = { done: 0, now: 0, ask: 0, failed: 0, todo: 0 };
  const steps = (n: number) => `${n} ${n === 1 ? "step" : "steps"}`;
  if (d.steps === 0) return { parts: none, words: "Not built yet" };
  const phase = run && phaseOf(kinds, run.phase);
  if (!phase) {
    if (d.data?.scan === "failed") return { parts: { ...none, failed: d.steps }, words: "The files could not be read" };
    const open = openChoices(d), checks = d.data?.checks ?? 0;
    if (open || checks) {
      const ask = Math.min(open || checks, d.steps);
      return { parts: { ...none, ask, todo: d.steps - ask },
               words: open ? `${open} ${open === 1 ? "choice" : "choices"} to review` : `${checks} to check in Data` };
    }
    return { parts: { ...none, todo: d.steps }, words: `Ready to run · ${steps(d.steps)}` };
  }
  if (phase.tone === "done") return { parts: { ...none, done: d.steps }, words: `Done · ${steps(d.steps)}` };
  if (!nodes?.length) return { parts: { ...none, todo: d.steps }, words: phase.words };
  const state = (n: RunNode) => n.running > 0 ? "now"
    : n.failed > 0 && n.done < n.total ? "failed"
    : n.total > 0 && n.done >= n.total ? "done" : "todo";
  const parts = { ...none };
  for (const n of nodes) parts[state(n)] += 1;
  const at = nodes.findIndex((n) => state(n) === (phase.tone === "wrong" ? "failed" : "now"));
  const where = at >= 0 ? `step ${at + 1} of ${nodes.length}` : `${parts.done} of ${steps(nodes.length)} done`;
  if (phase.tone === "wrong") return { parts, words: at >= 0 ? `Failed at ${nodes[at].process} · ${where}` : `${phase.words} · ${where}` };
  if (phase.ended) return { parts, words: `${phase.words} · ${where}` };
  return { parts, words: at >= 0 ? `${nodes[at].process} · ${where}` : `${phase.words} · ${where}` };
}

export const STAGE_WORDS: Record<Stage, string> = {
  done: "done", now: "running", look: "needs a look", failed: "failed", none: "not yet",
};

export function dataLine(d: Draft): string {
  if (!d.data) return "No data yet";
  if (d.data.scan === "scanning") return "Reading the files…";
  const n = d.data.samples;
  return `${n} ${n === 1 ? "sample" : "samples"}${d.data.checks ? ` · ${d.data.checks} to check` : ""}`;
}

/** *today, 10:00*, *yesterday*, *4 days ago*, or the date. */
export function when(iso: string, now = new Date()): string {
  const then = new Date(iso);
  const days = Math.floor((startOfDay(now) - startOfDay(then)) / 86_400_000);
  if (days <= 0) return `today, ${then.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return then.toLocaleDateString();
}

function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

export function elapsed(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  const m = Math.floor(s / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${m % 60} min` : m > 0 ? `${m} min ${s % 60} s` : `${s} s`;
}
