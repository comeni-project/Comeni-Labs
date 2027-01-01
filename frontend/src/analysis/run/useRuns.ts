import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { get, post } from "../../api/client";
import type { components } from "../../api/schema";
import type { AuthoringSession } from "../../api/types";
import { get as fromWiener, text } from "../../wiener/api/client";
import type { components as wiener } from "../../wiener/api/schema";
import { hasEnded, useWienerKinds } from "../../wiener/kinds";
import { numbered, type ProcessRow, type RunNode, type StepFacts, type Task } from "./model";

type DraftsPage = components["schemas"]["DraftsPage"];
type RunsPage = wiener["schemas"]["RunsPage"];
type Manifest = wiener["schemas"]["Manifest"];
export type Drawing = components["schemas"]["Drawing"];

/** **Runs of this analysis**: the runs it sent, all of them, asked of Wiener by its id (keys and
 *  one source), newest first. */
export function useAnalysisRuns(draftId: string) {
  const drafts = useQuery({ queryKey: ["drafts"], queryFn: () => get<DraftsPage>("/pipeline/drafts") });
  const runs = useQuery({
    queryKey: ["runs", "analysis", draftId],
    queryFn: () => fromWiener<RunsPage>(`/api/runs?analysis=${encodeURIComponent(draftId)}`),
    refetchInterval: 5_000,
    retry: false,
  });
  const row = drafts.data?.drafts?.find((d) => d.id === draftId);
  const list = numbered(runs.data?.runs ?? []);
  const kinds = useWienerKinds().data;
  return {
    list,
    row,
    loading: drafts.isPending || (runs.isPending && !runs.isError),
    error: runs.error,
    live: list.some(({ run }) => !hasEnded(kinds, run.phase)),
  };
}

/** The analysis's pipeline **as it is now**, as Build draws it: for Data, and for what a new run
 *  would use. A run's own page draws the run's own file (`useRunDrawing`). Opens the draft's one
 *  conversation, as Build. */
export function useBuildCanvas(draftId: string) {
  return useQuery({
    queryKey: ["run-canvas", draftId],
    queryFn: async () => {
      const { session_id } = await post<{ session_id: string }>(
        `/pipeline/drafts/${encodeURIComponent(draftId)}/session`, {});
      return await get<AuthoringSession>(`/pipeline/authoring/${session_id}`);
    },
    staleTime: 60_000,
  });
}

/** **The pipeline this run used**, drawn from its own file: the analysis may have been changed, or
 *  built again, since. Mendel draws it as it draws Build's, and stores nothing; the browser carries
 *  the file between the two services, as it does for a run. */
export function useRunDrawing(runId: string) {
  return useQuery({
    queryKey: ["run-drawing", runId],
    queryFn: async () => post<Drawing>("/pipeline/drawing", { text: await text(`/api/runs/${runId}/pipeline`) }),
    staleTime: Infinity,  // a run's file never changes
    retry: false,
  });
}

/** **The kept pipeline, drawn**: the analysis's saved `pipeline.yml`, drawn as `useRunDrawing`
 *  draws a run's. Nothing to draw until the analysis has been kept. */
/** The kept `pipeline.yml`, as the file's text: the route answers it inside JSON, with the
 *  file's sections beside it, so reading the response as text would be the JSON, not the file. */
export async function keptText(draftId: string): Promise<string> {
  return (await get<components["schemas"]["Artifact"]>(`/pipeline/drafts/${encodeURIComponent(draftId)}/artifact`)).text;
}

export function useKeptDrawing(draftId: string, kept: boolean) {
  return useQuery({
    queryKey: ["kept-drawing", draftId],
    queryFn: async () => post<Drawing>("/pipeline/drawing", { text: await keptText(draftId) }),
    enabled: kept,
    retry: false,
  });
}

/** What Run needs of each step, by step id. */
export function factsOf(drawing: Drawing | undefined): Record<string, StepFacts> {
  return Object.fromEntries((drawing?.steps ?? []).map((s) => [s.id, {
    does: s.does,
    perSample: s.runs === "per_item",
    gathers: s.ports.some((p) => p.side === "in" && p.gathers),
  }]));
}

/** **A run's steps, as Wiener counts them**: one query for the run page and Home, read again
 *  while the run is live. */
export function graphQuery(runId: string, live: boolean) {
  return {
    queryKey: ["run-graph", runId],
    queryFn: () => fromWiener<{ nodes: RunNode[]; inferred?: boolean }>(`/api/runs/${runId}/graph`),
    refetchInterval: live ? 4_000 : (false as const),
  };
}

/** One run's record, read again while it is live. */
export function useRun(runId: string) {
  const kinds = useWienerKinds().data;
  const state = useQuery({
    queryKey: ["run", runId],
    queryFn: () => fromWiener<RunState>(`/api/runs/${runId}`),
    refetchInterval: (q) => (q.state.data && hasEnded(kinds, q.state.data.phase) ? false : 4_000),
  });
  const live = !state.data || !hasEnded(kinds, state.data.phase);
  const overview = useQuery({
    queryKey: ["overview", runId],
    queryFn: () => fromWiener<{ rows: ProcessRow[] }>(`/api/runs/${runId}/overview`),
    refetchInterval: live ? 4_000 : false,
  });
  const graph = useQuery(graphQuery(runId, live));
  // **Read once more when it ends** (walk 2026-11-16): polling stops with the run, and the last
  // poll can land before the last task, leaving a finished run at "4 of 5".
  const wasLive = useRef(live);
  const { refetch: again } = overview;
  const { refetch: redraw } = graph;
  useEffect(() => {
    if (wasLive.current && !live) { void again(); void redraw(); }
    wasLive.current = live;
  }, [live, again, redraw]);
  return { state, overview, graph, live };
}

export type RunState = {
  run_id: string;
  phase: string;
  counts: { succeeded: number; failed: number; cached: number; running: number; submitted: number };
  started_at_ms: number | null;
  ended_at_ms: number | null;
  executor?: string;
  /** Which runner launched it (#618): `local`, or a name from Settings → Running. */
  runner?: string;
  /** Why it ended before Nextflow could say; empty otherwise. */
  stopped?: string;
  name?: string;
  work_cleared?: boolean;
  last_activity_ms?: number | null;
};

/** One sample of a run. Its tasks and output files are named by `key`; a person knows its `name`. */
export type RunSample = { key: string; name: string; files: { name: string }[] };

type RunData = {
  samples: RunSample[];
  /** A reference's file name, by type. */
  references: Record<string, string>;
  /** False for a run from before 0.0.5: what is shown is the analysis's data now, and says so. */
  kept: boolean;
};

/** **The data this run read** (its manifest), whatever the analysis holds now: a renamed or removed
 *  sample does not change a finished run. */
export function useRunData(runId: string): RunData {
  const manifest = useQuery({
    queryKey: ["run-manifest", runId],
    queryFn: () => fromWiener<Manifest>(`/api/runs/${runId}/manifest`),
    staleTime: Infinity,
    retry: false,
  });
  const before = manifest.isError;
  // **A run's samples are its own record's** (usability part 9): one that kept no record of its
  // data is named by the samples its steps ran on, never by the analysis's data as it is now.
  const ran = useQuery({
    queryKey: ["run-task-tags", runId],
    queryFn: () => fromWiener<{ tasks: Task[] }>(`/api/runs/${runId}/tasks?limit=500`),
    enabled: before,
  });
  const drawing = useRunDrawing(runId);
  if (before) {
    // Only steps that run per sample tag their tasks with a sample; another tags what it read.
    const perSample = new Set((drawing.data?.steps ?? []).filter((st) => st.runs === "per_item").map((st) => st.process));
    const tags = [...new Set((ran.data?.tasks ?? []).filter((t) => perSample.has(t.process))
      .map((t) => t.tag).filter((t): t is string => !!t))].sort();
    return { kept: false, samples: tags.map((tag) => ({ key: tag, name: tag, files: [] })), references: {} };
  }
  const data = manifest.data?.data;
  return {
    kept: true,
    samples: data ? (data.samples ?? []).filter((s) => !s.left_out) : sent(manifest.data),
    references: Object.fromEntries((data?.references ?? []).map((r) => [r.type_id, r.file.name])),
  };
}

/** A run sent by hand describes no samples, only which files it gave each. */
function sent(manifest: Manifest | undefined): RunSample[] {
  const found = new Map<string, RunSample>();
  for (const file of manifest?.delivered ?? []) {
    if (!file.sample) continue;
    const sample = found.get(file.sample) ?? { key: file.sample, name: file.sample, files: [] };
    sample.files.push({ name: file.name });
    found.set(file.sample, sample);
  }
  return [...found.values()];
}

/** What a person calls a sample, from the key its tasks and files carry. */
export function nameOfSample(samples: RunSample[], key: string | null | undefined): string {
  return samples.find((s) => s.key === key)?.name ?? key ?? "";
}
