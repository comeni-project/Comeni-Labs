import type { Positions } from "../../build/geometry";
import { LivingCanvas } from "../../build/living/LivingCanvas";
import { Loading } from "../../ui/States";
import type { StepProgress } from "../../build/living/LivingNode";
import { bytes } from "../../format";
import { progressOf, type ProcessRow, type RunNode, type StepFacts } from "./model";
import { seconds } from "./units";
import { type Drawing, factsOf, useRunData, useRunDrawing } from "./useRuns";

/** **The run, drawn on Build's canvas** (#511, `Run.dc.html`): the steps of the pipeline it used,
 *  from the run's own file, each with how far it has got. The one other drawing is of a run whose
 *  pipeline file is gone (#613). */
export function RunCanvas({ draftId, runId, nodes, inferred = false, samples, live, selected, onSelect, lit = null, focus = null, fit = true, fitTo = null, rows }: {
  draftId: string;
  /** The run's steps as `/overview` measures them, for each step's hover card. */
  rows?: ProcessRow[];
  runId: string;
  nodes: RunNode[];
  /** `/graph`'s `inferred`: the run's pipeline file is gone, and `nodes` are what its tasks recorded. */
  inferred?: boolean;
  samples: number;
  live: boolean;
  selected: string | null;
  onSelect: (step: string | null) => void;
  /** Steps to light, the rest faded (Outputs: a file's way through the pipeline). */
  lit?: string[] | null;
  /** The step brought on screen when it changes. */
  focus?: string | null;
  /** Fit the whole drawing when it opens (Overview); Outputs fits a file's path with `fitTo`. */
  fit?: boolean;
  /** Steps fitted in view when they change (Outputs: the lit path). */
  fitTo?: string[] | null;
}) {
  const drawing = useRunDrawing(runId);
  const { references } = useRunData(runId, draftId);
  if (inferred) return <Recorded nodes={nodes} live={live} selected={selected} onSelect={onSelect} />;
  if (drawing.isPending) return <Loading what="the pipeline" />;
  const frame = drawing.data;
  if (!frame) return <p className="m-0 p-4 text-[13px] text-ink-3">The pipeline this run used could not be drawn.</p>;
  const facts = factsOf(frame);
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const progress = Object.fromEntries(frame.steps.map((s) => [s.id, progressOf(byId[s.id], facts[s.id], samples, live)]));
  return (
    <LivingCanvas
      {...drawn(frame, samples)}
      selected={selected}
      onSelect={onSelect}
      samples={samples || undefined}
      progress={progress}
      animateProgress={live}
      howItWent={rows ? Object.fromEntries(nodes.map((n) => [n.id, <Went key={n.id} node={n} row={rows.find((r) => r.process === n.process)} />])) : undefined}
      given={references}
      lit={lit}
      focus={focus}
      fitOnOpen={fit}
      fitTo={fitTo}
    />
  );
}

/** **A drawing as Build's canvas takes it**: the pipeline's graph, where each step sits, the steps
 *  by id, and its channels with the sample count. A run's page and Home's preview both draw this. */
export function drawn(frame: Drawing, samples: number) {
  return {
    graph: frame.graph,
    positions: frame.placement as Positions,
    steps: Object.fromEntries(frame.steps.map((s) => [s.id, s])),
    channels: frame.channels.map((channel) => channel.grain === "sample" ? { ...channel, count: samples } : channel),
    authors: {},
  };
}

const SHADE: Record<StepProgress["state"], string> = {
  done: "var(--done)", running: "var(--now)", waiting: "var(--line-2)", failed: "var(--needs-you)",
};

/** **A run whose pipeline file is gone, drawn from its tasks** (#613, the operator's choice): one
 *  box per step its tasks name, in the order they started, each with how far it got. Not the
 *  analysis's canvas, which may have changed since, and no lines between them: nothing the run
 *  recorded says how its steps connect. */
function Recorded({ nodes, live, selected, onSelect }: {
  nodes: RunNode[]; live: boolean; selected: string | null; onSelect: (step: string | null) => void;
}) {
  const facts: StepFacts = { perSample: true, gathers: false };
  return (
    <div className="flex h-full flex-col gap-3 overflow-auto p-4">
      <p className="m-0 max-w-[60ch] text-[13px] text-ink-2">
        This run's pipeline file is no longer kept, so its steps are drawn from the tasks it recorded,
        in the order they started. How they connect was not recorded.
      </p>
      <ol className="m-0 flex list-none flex-wrap gap-2 p-0">
        {nodes.map((node) => {
          const progress = progressOf(node, facts, 0, live);
          const on = selected === node.id;
          return (
            <li key={node.id}>
              <button type="button" data-testid={`recorded-${node.id}`} aria-pressed={on}
                      onClick={() => onSelect(on ? null : node.id)}
                      className="flex min-w-[11rem] flex-col items-start gap-1 rounded-md border bg-surface px-3 py-2 text-left"
                      style={{ borderColor: on ? "var(--ink)" : "var(--line)", borderLeft: `4px solid ${SHADE[progress.state]}` }}>
                <span className="font-mono text-[12px] text-ink">{node.process}</span>
                <span className="text-[12px] text-ink-3">{progress.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** **How a step went**, under its hover card on the run's canvas: how many ran and were retried,
 *  its longest time, its peak memory of what it asked, its cores used of what it asked. */
function Went({ node, row }: { node: RunNode; row?: ProcessRow }) {
  if (!row || node.total === 0) return null;
  const retried = Math.max(0, node.attempts - node.done - node.failed);
  const cores = row.cpus_asked && row.cpu_used_pct != null ? Math.round(row.cpus_asked * row.cpu_used_pct / 10) / 10 : null;
  return (
    <span className="grid grid-cols-[62px_1fr] gap-x-2 gap-y-[2px] pt-[6px] border-t border-line-soft text-[12px]">
      <span className="text-ink-3">Ran</span>
      <span>{node.done} of {node.total} done{node.failed ? `, ${node.failed} failed` : ""}{retried ? `, ${retried} retried` : ", none retried"}</span>
      {row.realtime_ms != null && <><span className="text-ink-3">Time</span><span className="font-data">{seconds(row.realtime_ms)}</span></>}
      {row.memory_peak_bytes != null && (
        <><span className="text-ink-3">Memory</span>
          <span className="font-data">{bytes(row.memory_peak_bytes)}{row.memory_asked_bytes ? ` of ${bytes(row.memory_asked_bytes)} asked` : ""}</span></>
      )}
      {cores !== null && <><span className="text-ink-3">Cores</span><span className="font-data">{cores} of {row.cpus_asked}</span></>}
      <span className="col-span-2 pt-1 text-[12px] font-semibold text-now-ink">Click to open in Steps</span>
    </span>
  );
}
