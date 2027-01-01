import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";

import { useUrlState } from "../../app/useUrlState";
import { get as fromWiener } from "../../wiener/api/client";
import { progressOf, taskWords, type ProcessRow, type RunNode, type Task } from "./model";
import { RunCanvas } from "./RunCanvas";
import { seconds } from "./units";
import { factsOf, nameOfSample, useRun, useRunData, useRunDrawing, type RunSample } from "./useRuns";
import { bytes } from "../../format";

/** Run's Steps (`Run.dc.html`): the pipeline, and under it the samples of the step picked on it.
 *  **The pick is in the address** (`?step=`); with none, the failed step, else the last that ran.
 *  When each step ran is on the overview's timeline. */
export function Steps({ runId, live }: { runId: string; live: boolean }) {
  const [picked, setStep] = useUrlState("step", "");
  const run = useRun(runId);
  const { samples } = useRunData(runId);
  const nodes = run.graph.data?.nodes ?? [];
  const step = picked || (nodes.find((n) => n.failed > 0) ?? [...nodes].reverse().find((n) => n.done + n.running > 0))?.id || "";
  const row = run.overview.data?.rows?.find((r) => r.process === nodes.find((n) => n.id === step)?.process);

  return (
    <>
      <section aria-label="Pipeline" className="relative h-[min(52vh,520px)] min-h-[360px] flex flex-col bg-surface border border-line rounded-panel overflow-hidden">
        <RunCanvas runId={runId} nodes={nodes} inferred={run.graph.data?.inferred} samples={samples.length} live={live}
                   rows={run.overview.data?.rows} selected={step || null} onSelect={(id) => setStep(id ?? "")} />
      </section>
      {step ? <StepTasks runId={runId} node={nodes.find((n) => n.id === step)} step={step} row={row}
                         samples={samples} live={live} />
        : <p className="m-0 text-[13px] text-ink-3">Click a step on the canvas to see its samples.</p>}
    </>
  );
}

type Filter = "all" | "running" | "waiting" | "failed" | "retried";

/** The picked step's tasks: one row a sample, with how it went, and a search. */
function StepTasks({ runId, node, step, row, samples, live }: {
  runId: string; node?: RunNode; step: string; row?: ProcessRow; samples: RunSample[]; live: boolean;
}) {
  const navigate = useNavigate();
  const [filter, setFilter] = useState<Filter>("all");
  const [find, setFind] = useState("");
  const drawing = useRunDrawing(runId);
  const facts = factsOf(drawing.data)[step];
  const built = drawing.data?.steps.find((s) => s.id === step);
  const tasks = useQuery({
    queryKey: ["step-tasks", runId, node?.process],
    queryFn: () => fromWiener<{ tasks: Task[] }>(`/api/runs/${runId}/tasks?process=${encodeURIComponent(node!.process)}&limit=500`),
    enabled: !!node,
    refetchInterval: live ? 4_000 : false,
  });
  const seen = tasks.data?.tasks ?? [];
  const byTag = new Map(seen.map((t) => [t.tag ?? "", t]));
  const rows = facts?.perSample
    ? [...samples.map((s) => ({ sample: s.name, task: byTag.get(s.key) })),
       ...seen.filter((t) => !samples.some((s) => s.key === t.tag)).map((t) => ({ sample: t.tag ?? `task ${t.task_id}`, task: t }))]
    : seen.length ? seen.map((t) => ({ sample: t.tag ? nameOfSample(samples, t.tag) : `task ${t.task_id}`, task: t as Task | undefined }))
    : [{ sample: facts?.gathers ? "all samples" : "reference", task: undefined as Task | undefined }];
  // A sample with no task waits while the run goes; once it is over, it did not run.
  const words = (task?: Task) => (task ? taskWords(task.status) : live ? "waiting" : "did not run");
  const count = (f: Filter) => rows.filter((r) => f === "all" || (f === "retried" ? (r.task?.attempts ?? 1) > 1 : words(r.task) === f)).length;
  const shown = rows.filter((r) => (filter === "all" || (filter === "retried" ? (r.task?.attempts ?? 1) > 1 : words(r.task) === filter))
    && r.sample.toLowerCase().includes(find.trim().toLowerCase()));
  const progress = progressOf(node, facts, samples.length, live);
  const filters: Filter[] = ["all", "running", "waiting", ...(count("failed") ? ["failed" as const] : []), "retried"];

  return (
    <section aria-label="Samples" className="bg-surface border border-line rounded-panel">
      <header className="flex flex-wrap items-center gap-3 px-5 pt-4 pb-3">
        <h2 className="m-0 text-[15.5px] font-semibold text-ink">{facts?.does ?? node?.process ?? step}</h2>
        {built && <span className="font-data text-[12px] text-ink-3">{node?.process ?? ""} {built.contract_id.split("@")[1]}</span>}
        <span className="text-[12.5px] text-ink-2">· {progress.label}</span>
        <span className="ml-auto flex flex-wrap items-center gap-[6px]">
          {filters.map((f) => (
            <button key={f} type="button" aria-pressed={filter === f} onClick={() => setFilter(f)}
                    className={`h-[28px] px-[10px] rounded-control border text-[12px] font-semibold cursor-pointer
                                ${filter === f ? "border-now-line bg-now-soft text-now-ink" : "border-line-2 bg-surface text-ink-2 hover:text-ink"}`}>
              {f[0].toUpperCase() + f.slice(1)} {count(f)}
            </button>
          ))}
          <input aria-label="Find a sample" placeholder="Find a sample" value={find} onChange={(e) => setFind(e.target.value)}
                 className="h-[28px] w-[150px] px-2 rounded-control border border-line-2 bg-surface text-[12.5px] text-ink" />
        </span>
      </header>
      <Figures node={node} row={row} tasks={seen} />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] border-collapse text-[13px]">
          <thead>
            <tr className="text-left text-[11.5px] text-ink-3">
              {["Sample", "Status", "Attempt", "Ran for", "Cores used", "Peak memory (RSS)", "Exit", ""].map((h) => (
                <th key={h} className="font-semibold px-5 py-2 border-t border-line-soft">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map(({ sample, task }) => {
              const state = words(task);
              const note = !task ? (live ? (facts?.gathers ? "starts when every sample is done" : "queued") : "did not run")
                : task.attempts > 1 ? `attempt ${task.attempts}` : state === "failed" ? `exit ${task.latest_exit ?? "?"}` : "";
              return (
                <tr key={sample} data-testid={`task-row-${sample}`} className="border-t border-line-soft">
                  <td className="px-5 py-[8px] font-data text-ink">{sample}</td>
                  <td className="px-5 py-[8px]">
                    <span className="flex items-center gap-[6px] text-ink-2">
                      <span aria-hidden className="w-[7px] h-[7px] rounded-full" style={{ background: DOT[state] }} />{state}
                    </span>
                  </td>
                  <td className={`px-5 py-[8px] font-data ${(task?.attempts ?? 1) > 1 ? "text-measured-ink" : "text-ink-2"}`}>{task?.attempts ?? 1}</td>
                  <td className="px-5 py-[8px] font-data text-ink-2">{task?.realtime_ms != null ? seconds(task.realtime_ms) : (task || live) && note ? note : "—"}</td>
                  <td className="px-5 py-[8px] font-data text-ink-2">{task?.pct_cpu != null ? `${cores(task.pct_cpu / 100)}${row?.cpus_asked ? ` of ${row.cpus_asked}` : ""}` : "—"}</td>
                  <td className="px-5 py-[8px]"><Memory task={task} /></td>
                  <td className="px-5 py-[8px] font-data text-ink-2">{task?.latest_exit ?? "—"}</td>
                  <td className="px-5 py-[8px] text-right">
                    {task && node && (
                      <button type="button" onClick={() => navigate(`../console?process=${encodeURIComponent(node.process)}`, { relative: "path" })}
                              className="h-[26px] px-[10px] rounded-control border border-line-2 bg-surface text-[12px] font-semibold text-ink cursor-pointer hover:bg-surface-2">
                        Log
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {shown.length === 0 && <p className="m-0 px-5 py-3 text-[13px] text-ink-3">No sample matches.</p>}
      </div>
    </section>
  );
}

const DOT: Record<string, string> = { done: "var(--done)", running: "var(--now)", waiting: "var(--line-2)", failed: "var(--needs-you)",
                                      "did not run": "var(--line-2)" };

function cores(n: number): string {
  return Number.isInteger(n) ? String(n) : n.toFixed(1);
}

/** A sample's peak memory: one number, on a bar measured against what its attempt asked. */
function Memory({ task }: { task?: Task }) {
  if (!task?.peak_rss_bytes) return <span className="font-data text-ink-3">—</span>;
  const asked = task.history?.[task.history.length - 1]?.memory_bytes ?? null;
  const share = asked ? Math.min(1, task.peak_rss_bytes / asked) : null;
  return (
    <span className="flex items-center gap-2" title={asked ? `${bytes(task.peak_rss_bytes)} of ${bytes(asked)} asked (${Math.round(share! * 100)}%)` : undefined}>
      {share !== null && (
        <span aria-hidden className="relative w-[120px] h-[10px] rounded-xs bg-surface-2">
          <span className="absolute inset-y-0 left-0 rounded-xs bg-[var(--data)]" style={{ width: `${share * 100}%` }} />
        </span>
      )}
      <span data-testid="memory" className="font-data text-ink-2 whitespace-nowrap">{bytes(task.peak_rss_bytes)}</span>
    </span>
  );
}

/** **The step, in figures** (Seqera's task view): samples done, the longest, cores and memory used
 *  of what it asked, and the data it read and wrote, from the run's measures of the step. */
function Figures({ node, row, tasks }: { node?: RunNode; row?: ProcessRow; tasks: Task[] }) {
  const longest = tasks.reduce((top, t) => Math.max(top, t.realtime_ms ?? 0), 0);
  const used = row?.cpu_used_pct != null ? row.cpu_used_pct / 100 : null;
  const memShare = row?.memory_peak_bytes && row.memory_asked_bytes ? row.memory_peak_bytes / row.memory_asked_bytes : null;
  const cell = (label: string, value: string, sub = "", bar: number | null = null) => (
    <li key={label} className="flex flex-col gap-[2px] min-w-0">
      <span className="text-[11.5px] text-ink-3">{label}</span>
      <span className="text-[16px] font-semibold text-ink tabular-nums">{value}{sub && <span className="ml-[5px] text-[12px] font-normal text-ink-3">{sub}</span>}</span>
      {bar !== null && <span aria-hidden className="block h-[4px] mt-1 rounded-xs bg-surface-2"><span className="block h-[4px] rounded-xs bg-[var(--data)]" style={{ width: `${Math.min(1, bar) * 100}%` }} /></span>}
    </li>
  );
  return (
    <ul aria-label="The step, in figures" className="list-none m-0 px-5 pb-4 grid grid-cols-2 lg:grid-cols-5 gap-5">
      {cell("Samples", node ? `${node.done} of ${node.total}` : "—", "done")}
      {cell("Longest", longest ? seconds(longest) : "—")}
      {cell("Cores used, of asked", used !== null ? cores(used) : "—", row?.cpus_asked ? `of ${row.cpus_asked}` : "", used !== null && row?.cpus_asked ? used / row.cpus_asked : null)}
      {cell("Peak memory, of asked", memShare !== null ? `${Math.round(memShare * 100)}%` : "—",
            row?.memory_peak_bytes && row.memory_asked_bytes ? `${bytes(row.memory_peak_bytes)} of ${bytes(row.memory_asked_bytes)}` : "", memShare)}
      {cell("Read · written", row?.read_bytes != null ? `${bytes(row.read_bytes)} · ${bytes(row.write_bytes)}` : "—")}
    </ul>
  );
}
