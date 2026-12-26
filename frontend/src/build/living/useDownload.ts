import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useAnalysisRuns } from "../../analysis/run/useRuns";
import type { RunRow } from "../../analysis/run/model";
import { hasEnded, phaseOf, useWienerKinds } from "../../wiener/kinds";
import { post } from "../../api/client";
import type { components } from "../../api/schema";
import { get as fromWiener } from "../../wiener/api/client";
import type { components as wiener } from "../../wiener/api/schema";

export type DownloadOption = components["schemas"]["DownloadOptionView"];
type Results = wiener["schemas"]["ResultsOut"];

/** **What a download may hold is the server's list**: this keeps what is ticked and knows no option
 *  by name. An option is on when the person, or failing that the server, says so; when it can be
 *  met; and when what it requires is on too.
 *
 *  **Asking keeps the pipeline** when it is new or changed, since a download is of a kept one, so
 *  this asks once each time the menu opens. */
export function useDownloadOptions(draftId: string) {
  const client = useQueryClient();
  const asked = useQuery({
    queryKey: ["download-options", draftId],
    queryFn: async () => {
      const found = await post<DownloadOption[]>(`/pipeline/drafts/${encodeURIComponent(draftId)}/download/options`, {});
      void client.invalidateQueries({ queryKey: ["drafts"] });  // it may have been kept just now
      return found;
    },
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  const [said, setSaid] = useState<Record<string, boolean>>({});
  const options = asked.data ?? [];
  const byKey = new Map(options.map((o) => [o.key, o]));
  const available = (o: DownloadOption): boolean => {
    const needed = o.requires ? byKey.get(o.requires) : null;
    return !o.refused && (!needed || on(needed));
  };
  const on = (o: DownloadOption): boolean => available(o) && (said[o.key] ?? o.default);
  const flip = (o: DownloadOption) => setSaid((before) => {
    const next = { ...before, [o.key]: !on(o) };
    // What required it goes back to the server's answer, so a choice of data is made again.
    if (on(o)) for (const other of options) if (other.requires === o.key) delete next[other.key];
    return next;
  });
  return { options, on, available, flip, loading: asked.isPending, error: asked.error };
}

export type FinishedRun = { run: RunRow; n: number; earlier: boolean; words: string };

/** The results a download may go with: a finished run's, the newest that succeeded first. They are
 *  Wiener's, so they come as a zip of their own. */
export function useDownloadResults(draftId: string) {
  const { list, row, loading } = useAnalysisRuns(draftId);
  const [wanted, setWanted] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);
  const kinds = useWienerKinds().data;
  const done = list.filter(({ run }) => hasEnded(kinds, run.phase));
  const worked = ({ run }: { run: RunRow }) => phaseOf(kinds, run.phase)?.tone === "done";
  const runs: FinishedRun[] = [...done.filter(worked), ...done.filter((r) => !worked(r))]
    .map((r) => ({ ...r, words: phaseOf(kinds, r.run.phase)?.words ?? "",
                   earlier: !!row?.run_identity && r.run.run_identity !== row.run_identity }));
  const chosen = runs.find(({ run }) => run.id === picked) ?? runs[0] ?? null;
  const results = useQuery({
    queryKey: ["download-results", chosen?.run.id],
    queryFn: () => fromWiener<Results>(`/api/runs/${chosen!.run.id}/results?limit=1`),
    enabled: chosen !== null,
    retry: false,
  });
  const held = results.data ?? null;
  const refused = chosen === null ? (loading ? null : "No finished run yet")
    : results.isError || (held && !held.total) ? "This run published no results" : null;
  const available = held !== null && held.total! > 0;
  return { runs, chosen, pick: setPicked, held, refused, available, on: wanted && available,
           flip: () => setWanted(!wanted) };
}
