import { useMutation, useQueryClient } from "@tanstack/react-query";

import { post as toWiener } from "../../wiener/api/client";
import type { components as wiener } from "../../wiener/api/schema";

type Home = wiener["schemas"]["Homecoming"];

/** Whether everything a run on a cluster published is here. A copy that lost files used to read as
 *  a run that made fewer. */
export function ResultsHome({ runId, home, live }: { runId: string; home?: Home; live: boolean }) {
  const client = useQueryClient();
  const fetchAgain = useMutation({
    mutationFn: () => toWiener<Home>(`/api/runs/${runId}/results/fetch`, {}),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["results", runId] }),
  });
  if (!home || live || home.state === "home") return null;
  if (home.state === "away") {
    return <p role="status" className="m-0 text-[13px] text-now-ink">The results are being copied here…</p>;
  }
  return (
    <div role="alert" className="flex items-center gap-3 flex-wrap px-4 py-3 rounded-panel bg-needs-you-soft text-[13px] text-needs-you-ink">
      <span className="flex-1 min-w-0"><b>The results are not all here.</b> {home.problem}.
        {fetchAgain.error && ` ${fetchAgain.error.message}`}</span>
      <button type="button" disabled={fetchAgain.isPending} onClick={() => fetchAgain.mutate()}
              className="h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[13px] text-ink cursor-pointer">
        Copy them again
      </button>
    </div>
  );
}
