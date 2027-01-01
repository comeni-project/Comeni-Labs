/** What Run's pages say, derived from what Wiener recorded and what the analysis is (#511). Pure:
 *  every number on Overview, the canvas and Steps comes from here, so they cannot disagree. */
import type { StepProgress } from "../../build/living/LivingNode";
import type { components as wiener } from "../../wiener/api/schema";

export type RunRow = wiener["schemas"]["RunRow"];
export type ProcessRow = wiener["schemas"]["ProcessRowOut"];
export type Task = wiener["schemas"]["TaskOut"];

/** A step of the run's graph, as `/runs/{id}/graph` draws it: its id is the pipeline's step id. */
export type RunNode = {
  id: string; process: string;
  done: number; failed: number; running: number; total: number; attempts: number;
};
export type Bar = {
  task_id: number; attempt: number; status: string;
  start_ms: number; end_ms: number | null; row: number;
};
export type Lane = { process: string; declared: boolean; bars: Bar[]; rows: number; dense: number };
export type TimelineData = { lanes: Lane[]; from_ms: number; to_ms: number; open: boolean };

/** What Run needs to know of a step from Build: what it does, and whether it runs per sample. */
export type StepFacts = { does?: string | null; perSample: boolean; gathers: boolean };

/** **The analysis that sent a run** (keys and one source): its upload names it, and that is the
 *  one key. None for a run no analysis sent: a Forge test, a registry test, a hand upload, or one
 *  whose analysis was deleted. Home names runs with it. */
export function ownerOf<D extends { id: string }>(run: RunRow, drafts: D[]): D | undefined {
  return run.analysis ? drafts.find((d) => d.id === run.analysis) : undefined;
}

/** An analysis's runs, as Wiener gives them for `?analysis=`, newest first, each with its number:
 *  Run 1 is the first sent. Wiener gives all of them, so a number never shifts. */
export function numbered(runs: RunRow[]): { run: RunRow; n: number }[] {
  const ordered = [...runs].sort((a, b) => a.submitted_at.localeCompare(b.submitted_at));
  return ordered.map((run, i) => ({ run, n: i + 1 })).reverse();
}

/** How the samples stand: finished every per-sample step, started one, or not started. A sample
 *  is finished once the slowest per-sample step has done it; the counts never exceed `total`. */
/** How many samples are finished, going and waiting. `ends` are the per-sample steps a sample
 *  leaves the pipeline through: a sample is finished when they have it. **Not every per-sample
 *  step**: a sample goes through one of two aligners, and a measuring step is skipped when its
 *  samplesheet gives the value, so a minimum over them all read 0 of 5 on a finished run. */
export function samplesOf(rows: ProcessRow[], perSample: Set<string>, total: number,
                          ends: Set<string> = perSample) {
  const mine = rows.filter((r) => perSample.has(r.process));
  if (!total || perSample.size === 0) return { finished: 0, inProgress: 0, waiting: total, total };
  const doneOf = (p: string) => rows.find((r) => r.process === p)?.done ?? 0;
  const last = [...ends].filter((p) => perSample.has(p));
  const finished = Math.min(total, ...(last.length ? last : [...perSample]).map(doneOf));
  const started = Math.min(total, Math.max(0, ...mine.map((r) => r.done + r.running + r.failed)));
  const inProgress = Math.max(0, started - finished);
  return { finished, inProgress, waiting: Math.max(0, total - finished - inProgress), total };
}

/** One step's progress, as its node and the tasks panel say it. */
export function progressOf(node: RunNode | undefined, facts: StepFacts | undefined, samples: number,
                           live: boolean): StepProgress {
  // Ended runs have their actual task counts, including branches taking only some samples.
  const of = facts?.perSample
    ? !live && node?.total ? node.total : Math.max(samples, node?.total ?? 0)
    : 1;
  const done = Math.min(of, node?.done ?? 0);
  const running = node?.running ?? 0;
  if (node?.failed) return { state: "failed", done, running, of, label: `${node.failed} failed` };
  if (done >= of && (node?.total ?? 0) > 0) {
    return { state: "done", done, running: 0, of, label: of > 1 ? `${of} of ${of}` : "done" };
  }
  if (done || running) {
    return { state: "running", done, running, of,
             label: `${done} of ${of}${running ? ` · ${running} running` : ""}` };
  }
  const label = !live ? "did not run" : facts?.gathers && samples > 1 ? `after all ${samples}` : "waiting";
  return { state: "waiting", done: 0, running: 0, of, label };
}

/** *When each step ran*: from its first task starting to its last finishing, and its slowest task. */
export function ganttOf(timeline: TimelineData, now: number) {
  const to = timeline.open ? Math.max(timeline.to_ms, now) : timeline.to_ms;
  return {
    from: timeline.from_ms,
    to,
    rows: timeline.lanes.filter((l) => l.bars.length > 0).map((lane) => {
      const ends = lane.bars.map((b) => b.end_ms ?? to);
      return {
        process: lane.process,
        start: Math.min(...lane.bars.map((b) => b.start_ms)),
        end: Math.max(...ends),
        live: lane.bars.some((b) => b.end_ms === null),
        slowest: Math.max(...lane.bars.map((b, i) => ends[i] - b.start_ms)),
      };
    }).sort((a, b) => a.start - b.start),
  };
}

const GB = 2 ** 30;

/** Steps that asked for far more memory than they used: at least 4 GB asked, eight times the peak.
 *  The two that left most unused, so a run of small test data does not list every step. */
export function overAsked(rows: ProcessRow[]): { process: string; asked: number; used: number }[] {
  return rows.filter((r) => r.done > 0 && r.memory_asked_bytes && r.memory_peak_bytes
                            && r.memory_asked_bytes >= 4 * GB
                            && r.memory_asked_bytes >= 8 * r.memory_peak_bytes)
    .map((r) => ({ process: r.process, asked: r.memory_asked_bytes!, used: r.memory_peak_bytes! }))
    .sort((a, b) => (b.asked - b.used) - (a.asked - a.used))
    .slice(0, 2);
}

/** Why a task ran again, from its attempts: *ran out of memory at 8 GB, finished with 16 GB*. */
export function retryWhy(task: Task, size: (bytes: number | null | undefined) => string): string {
  const first = task.history[0];
  const last = task.history[task.history.length - 1];
  const killed = first && (first.exit === 137 || first.signal === "SIGKILL" || first.signal === "9");
  const done = task.status === "COMPLETED" || task.status === "CACHED";
  const before = killed ? `ran out of memory at ${size(first.memory_bytes)}` : `attempt 1 stopped (exit ${first?.exit ?? "?"})`;
  return done ? `${before}, finished with ${size(last?.memory_bytes)}` : `${before}; attempt ${task.attempts} running`;
}

/** A task's state in the board's words. */
export function taskWords(status: string | undefined): "done" | "running" | "waiting" | "failed" {
  if (status === "COMPLETED" || status === "CACHED") return "done";
  if (status === "FAILED" || status === "ABORTED") return "failed";
  if (status === "RUNNING") return "running";
  return "waiting";
}

/** **A run's headline**, one owner for every screen that says how far a run got: its steps
 *  finished of the pipeline's, its failures, how long, and where when that is this computer. A
 *  finished run whose record lacks some steps says they did not run, so "Done" never sits beside
 *  "2 of 7" unexplained (audit finding 1). */
export function runSummary({ nodes, ended, elapsed, where }: {
  nodes: RunNode[]; ended: boolean; elapsed: string; where: string | null;
}): string {
  const finished = nodes.filter((n) => n.total > 0 && n.done >= n.total).length;
  const failed = nodes.reduce((sum, n) => sum + n.failed, 0);
  const unreached = ended && failed === 0 ? nodes.filter((n) => n.total === 0).length : 0;
  const steps = unreached
    ? `${finished} of ${nodes.length} steps ran · ${unreached} did not run`
    : `${finished} of ${nodes.length} steps`;
  const failures = failed ? `${failed} failed` : "no failures";
  return `${steps} · ${failures} · ${elapsed}${where ? ` on ${where}` : ""}`;
}

/** **Which absence a run's outputs are**, in one sentence, one owner for Outputs and the overview:
 *  still running, finished and published nothing, or no record of publishing at all. None when
 *  there are files. */
export function absenceOf(results: { total: number; published: boolean } | undefined, live: boolean): string | null {
  if (!results || results.total > 0) return null;
  if (live) return "Nothing published yet.";
  return results.published ? "This run published no files." : "This run kept no record of published files.";
}

/** The steps whose output nothing else reads: what a pipeline publishes. Measuring steps are not. */
export function endsOf<T extends { id: string }>(steps: T[], edges: { from_node: string }[]): T[] {
  const read = new Set(edges.map((e) => e.from_node));
  return steps.filter((s) => !read.has(s.id) && !/^measure_/.test(s.id));
}
