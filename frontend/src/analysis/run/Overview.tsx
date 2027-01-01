import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { Panel } from "../../ui/Panel";
import { get as fromWiener } from "../../wiener/api/client";
import { overAsked, progressOf, retryWhy, samplesOf, type RunNode, type Task } from "./model";
import { Measured } from "./Measured";
import { RunCanvas } from "./RunCanvas";
import { Usage } from "./Usage";
import { factsOf, nameOfSample, useRun, useRunData, useRunDrawing } from "./useRuns";
import { bytes } from "../../format";

/** Run's Overview (`Run.dc.html`): how far it has got first, then the live pipeline, what is worth a
 *  look, the results so far and this machine. */
export function Overview({ draftId, runId, base, live, stop, here }: {
  draftId: string; runId: string; base: string; live: boolean; stop: ReactNode;
  /** Whether it runs on this computer, so its use is drawn against this computer (#618). */
  here: boolean;
}) {
  const navigate = useNavigate();
  const run = useRun(runId);
  const { samples } = useRunData(runId, draftId);
  const facts = factsOf(useRunDrawing(runId).data);  // the run's own steps
  const nodes = run.graph.data?.nodes ?? [];
  const rows = run.overview.data?.rows ?? [];
  const perSample = new Set(nodes.filter((n) => facts[n.id]?.perSample).map((n) => n.process));
  const drawing = useRunDrawing(runId);
  const read = new Set((drawing.data?.graph.edges ?? []).map((e) => e.from_node));
  const ends = new Set(nodes.filter((n) => facts[n.id]?.perSample && !read.has(n.id)
    && !drawing.data?.steps.find((s) => s.id === n.id)?.measures).map((n) => n.process));
  const counted = samplesOf(rows, perSample, samples.length, ends);
  const retried = useQuery({
    queryKey: ["retried-tasks", runId],
    queryFn: () => fromWiener<{ tasks: Task[]; total: number }>(`/api/runs/${runId}/tasks?retried_only=true&limit=20`),
    refetchInterval: live ? 5_000 : false,
  });
  const failed = useQuery({
    queryKey: ["failed-tasks", runId],
    queryFn: () => fromWiener<{ tasks: Task[]; total: number }>(`/api/runs/${runId}/tasks?status=FAILED&limit=20`),
    refetchInterval: live ? 5_000 : false,
  });
  const nodeOf = (process: string) => nodes.find((n) => n.process === process);
  const nameOf = (process: string) => facts[nodeOf(process)?.id ?? ""]?.does ?? process;
  const stepLink = (process: string) => {
    const id = nodeOf(process)?.id;
    return id ? `${base}/steps?step=${encodeURIComponent(id)}` : `${base}/steps`;
  };
  const retries = retried.data?.total ?? 0;
  const togo = counted.inProgress + counted.waiting;
  // **Samples only when something runs per sample**; the run's header says how many steps are done.
  const bySteps = counted.total === 0 || perSample.size === 0;

  return (
    <>
      {live && !bySteps && (
        <section aria-label="How far it has got" className="bg-surface border border-line rounded-panel px-5 py-3 flex flex-col gap-[10px]">
          <div className="flex items-center gap-3">
            <p data-testid="run-status" className="m-0 text-[13px] text-ink-2">
              <b className="text-ink tabular-nums">{counted.finished}</b> of {counted.total} samples finished · {togo} to go
              {retries > 0 && ` · ${retries} ${retries === 1 ? "retry" : "retries"}`}
            </p>
            <span className="ml-auto flex items-center gap-2">{stop}</span>
          </div>
          <div aria-hidden className="flex h-[8px] rounded-full overflow-hidden bg-line-soft">
            <span style={{ width: `${(100 * counted.finished) / counted.total}%`, background: "var(--done)" }} />
            <span style={{ width: `${(100 * counted.inProgress) / counted.total}%`, background: "var(--now-mid)" }} />
          </div>
          <p className="m-0 flex flex-wrap gap-4 text-[12.5px] text-ink-2">
            <Legend colour="var(--done)">finished {counted.finished}</Legend>
            <Legend colour="var(--now-mid)">in progress {counted.inProgress}</Legend>
            <Legend colour="var(--line-2)">waiting {counted.waiting}</Legend>
          </p>
        </section>
      )}
      {live && bySteps && stop && <div className="flex justify-end">{stop}</div>}

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_380px] xl:grid-cols-[minmax(0,1fr)_440px] items-stretch flex-1">
        <Panel className="flex flex-col" title="Pipeline" actions={
          <Link to={`${base}/steps`} className="h-[28px] px-3 inline-flex items-center rounded-control border border-line-2 bg-surface text-[12.5px] font-semibold text-ink no-underline hover:bg-surface-2">Open</Link>
        }>
          <div className="relative flex-1 min-h-[440px] flex flex-col border-t border-line-soft" data-testid="run-pipeline">
            <RunCanvas draftId={draftId} runId={runId} nodes={nodes} inferred={run.graph.data?.inferred} samples={samples.length} live={live}
                       selected={null} onSelect={(step) => step && navigate(`${base}/steps?step=${encodeURIComponent(step)}`)} />
          </div>
        </Panel>
        <div className="flex flex-col gap-3 min-w-0">
          <WorthALook
            items={[
              ...(failed.data?.tasks ?? []).map((t) => ({
                key: `f${t.task_id}`, mark: "FAILED", tone: "needs-you" as const,
                what: <><b>{nameOf(t.process)}</b>{t.tag ? ` · ${nameOfSample(samples, t.tag)}` : ""} stopped{t.latest_exit != null ? ` (exit ${t.latest_exit})` : ""}.</>,
                to: stepLink(t.process),
              })),
              ...(retried.data?.tasks ?? []).map((t) => ({
                key: `r${t.task_id}`, mark: "RETRIED", tone: "measured" as const,
                what: <><b>{nameOf(t.process)}</b>{t.tag ? ` · ${nameOfSample(samples, t.tag)}` : ""} {retryWhy(t, bytes)}.</>,
                to: stepLink(t.process),
              })),
              ...overAsked(rows).map((m) => ({
                key: `m${m.process}`, mark: "MEMORY", tone: "plain" as const,
                what: <><b>{nameOf(m.process)}</b> asked {bytes(m.asked)}, used {bytes(m.used)}.</>,
                to: stepLink(m.process),
              })),
            ]}
          />
          <ResultsSoFar runId={runId} base={base} nodes={nodes} facts={facts} samples={samples.length} live={live} />
        </div>
      </div>
      {/* What the run measured beside what it was built on (issue 465): a disagreement flags the
          decisions that rested on the estimate. */}
      <Usage runId={runId} live={live} here={here} rows={rows} nameOf={nameOf} order={nodes.map((n) => n.process)} />
      <Measured runId={runId} live={live} samples={samples} />
    </>
  );
}

function Legend({ colour, children }: { colour: string; children: ReactNode }) {
  return (
    <span className="flex items-center gap-[6px]">
      <span aria-hidden className="w-[8px] h-[8px] rounded-full" style={{ background: colour }} />
      {children}
    </span>
  );
}

type Look = { key: string; mark: string; tone: "needs-you" | "measured" | "plain"; what: ReactNode; to: string };

const TONE = {
  "needs-you": { color: "var(--needs-you-ink)", background: "var(--needs-you-soft)" },
  measured: { color: "var(--measured-ink)", background: "var(--measured-soft)" },
  plain: { color: "var(--ink-2)", background: "var(--surface-2)" },
};

/** *Worth a look*: what stopped, what ran again and why, and what asked for far more than it used. */
function WorthALook({ items }: { items: Look[] }) {
  return (
    <Panel title="Worth a look" actions={<span className="text-[12.5px] text-ink-3 tabular-nums">{items.length}</span>}>
      {items.length === 0 ? (
        <p className="m-0 px-5 pb-4 text-[13px] text-ink-3">Nothing so far.</p>
      ) : (
        <ul aria-label="Worth a look" className="list-none m-0 p-0">
          {items.map((item) => (
            <li key={item.key} className="flex items-center gap-3 px-5 py-[10px] border-t border-line-soft">
              <span className="shrink-0 px-[6px] py-[2px] rounded-control text-[10.5px] font-semibold tracking-[.04em]" style={TONE[item.tone]}>
                {item.mark}
              </span>
              <span className="flex-1 min-w-0 text-[13px] text-ink">{item.what}</span>
              <Link to={item.to} className="shrink-0 h-[28px] px-3 inline-flex items-center rounded-control border border-line-2 bg-surface text-[12.5px] font-semibold text-ink no-underline hover:bg-surface-2">See</Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

/** *Results so far*: each step nothing else reads, with how much of it is there. */
function ResultsSoFar({ runId, base, nodes, facts, samples, live }: {
  runId: string; base: string; nodes: RunNode[];
  facts: ReturnType<typeof factsOf>; samples: number; live: boolean;
}) {
  const wires = useQuery({
    queryKey: ["run-graph", runId],
    queryFn: () => fromWiener<{ wires: { from_node: string; to_node: string }[] }>(`/api/runs/${runId}/graph`),
    select: (g) => g.wires,
  });
  const read = new Set((wires.data ?? []).map((w) => w.from_node));
  const ends = nodes.filter((n) => !read.has(n.id) && !/^measure_/.test(n.id));
  return (
    <Panel title={live ? "Results so far" : "Results"} actions={
      <Link to={`${base}/outputs`} className="h-[28px] px-3 inline-flex items-center rounded-control border border-line-2 bg-surface text-[12.5px] font-semibold text-ink no-underline hover:bg-surface-2">Outputs</Link>
    }>
      <ul aria-label="Results so far" className="list-none m-0 p-0">
        {ends.map((n) => {
          const p = progressOf(n, facts[n.id], samples, live);
          return (
            <li key={n.id} className="flex items-center gap-3 px-5 py-[9px] border-t border-line-soft text-[13px]">
              <span className="flex-1 text-ink">{facts[n.id]?.does ?? n.process}</span>
              <span className="font-data text-[12px] text-ink-2">{p.label}</span>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}

/** *This machine · now*: what a run here has to work with. */
