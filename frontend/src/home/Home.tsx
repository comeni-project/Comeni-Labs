import { useQueries, useQuery } from "@tanstack/react-query";
import { useCallback, useRef, useState } from "react";
import { Link } from "react-router";

import { get } from "../api/client";
import type { components } from "../api/schema";
import { analysisAddress } from "../app/address";
import { RailControls } from "../app/rail/RailContext";
import { useTitle } from "../app/useTitle";
import { useRunners, useWorkerHere } from "../analysis/run/runners";
import { graphQuery } from "../analysis/run/useRuns";
import { Failed, Loading } from "../ui/States";
import { get as fromWiener } from "../wiener/api/client";
import type { components as wiener } from "../wiener/api/schema";
import { phaseOf, useWienerKinds } from "../wiener/kinds";
import { Analyses, type Row } from "./Analyses";
import { Ask } from "./Ask";
import { NeedsYou, Overview } from "./Overview";
import { usePins } from "./pins";
import { inQueue, placesOf } from "./places";
import { Places } from "./Places";
import { Preview } from "./Preview";
import { type RunRow, dataLine, needsOf, ownerOf, standing } from "./progress";
import { useAiConfigured } from "./useAiConfigured";
import { Welcome } from "./Welcome";
import { SetupCard } from "../onboarding/SetupCard";

type DraftsPage = components["schemas"]["DraftsPage"];
type RunsPage = wiener["schemas"]["RunsPage"];

/** Home (mix H): where runs go, the question, every analysis, and beside them the overview or the
 *  selected analysis. Before there is any analysis it is Welcome instead.
 *
 *  **Never an inventory**: this page shows the laboratory's analyses and runs, never a contract id,
 *  a registry subject or a count of what the product knows.
 *
 *  Mendel and Wiener do not know each other; the browser joins them on the kept pipeline's digest.
 *  Wiener may be away, and then the analyses are still listed, without their runs. */
export function Home() {
  useTitle();
  const drafts = useQuery({ queryKey: ["drafts"], queryFn: () => get<DraftsPage>("/pipeline/drafts") });
  const runs = useQuery({
    queryKey: ["runs", "board"],
    queryFn: () => fromWiener<RunsPage>("/api/runs?limit=200"),
    retry: false,
    refetchInterval: 5_000,
  });
  // Each analysis's newest run, asked of Wiener by the one key: never joined from a capped page.
  const ids = (drafts.data?.drafts ?? []).map((d) => d.id);
  const latest = useQuery({
    queryKey: ["runs", "latest", ids],
    queryFn: () => fromWiener<{ latest: Record<string, RunRow> }>(`/api/runs/latest?analyses=${ids.join(",")}`),
    enabled: ids.length > 0,
    retry: false,
    refetchInterval: 5_000,
  });
  const runners = useRunners();
  const kinds = useWienerKinds().data;
  // Waited for with the rest, so the question box does not arrive after the page and lose typing.
  const model = useAiConfigured();
  const bar = useRef<HTMLInputElement>(null);
  const { pinned, toggle } = usePins();
  const [selected, setSelected] = useState<string | null>(null);
  const [download, setDownload] = useState(false);
  const select = useCallback((id: string | null) => { setSelected(id); setDownload(false); }, []);

  const analyses = drafts.data?.drafts ?? [];
  const board = runs.data?.runs ?? [];
  const runOf = (d: (typeof analyses)[number]) => latest.data?.latest[d.id];
  // Steps are counted only for runs that are live or went wrong: the rest say done or ready.
  const asked = analyses.map(runOf).filter((r) => r && phaseOf(kinds, r.phase)?.tone !== "done"
                                                     && phaseOf(kinds, r.phase)?.tone !== "stopped");
  const graphs = useQueries({ queries: asked.map((r) => graphQuery(r!.id, phaseOf(kinds, r!.phase)?.ended === false)) });
  const nodesFor = new Map(asked.map((r, i) => [r!.id, graphs[i]?.data?.nodes]));
  // Whether a worker is here changes what the page says only while runs wait for one.
  const worker = useWorkerHere(board.some((r) => phaseOf(kinds, r.phase)?.tone === "waiting"));

  if (drafts.isLoading || model.pending) return <Loading what="your analyses" />;
  if (drafts.error) return <Failed error={drafts.error} />;
  if (!analyses.length) return <Welcome />;

  const places = placesOf(runners.data?.runners ?? [], board, kinds);
  const rows: Row[] = analyses.map((d) => {
    const run = runOf(d);
    const place = run && places.find((p) => p.waiting.some((w) => w.id === run.id));
    const phase = run && phaseOf(kinds, run.phase);
    return {
      draft: d,
      // A queued run says what is ahead of it; its place's queue is on hover (board row 10).
      standing: place
        ? { ...standing(d, run, undefined, kinds), words: `Queued · ${inQueue(place.waiting.findIndex((w) => w.id === run!.id) + 1)}` }
        : standing(d, run, run && nodesFor.get(run.id), kinds),
      needsYou: needsOf(d, run, kinds).length > 0,
      // Running and queued apart (audit finding 8): a queued run is not running.
      running: phase?.ended === false && !place,
      ran: !!run,
      runId: run?.id,
      queue: place ? { place: place.label, names: place.waiting.map((w) => ({
        // A run no analysis sent is a tool test, as the place's card says.
        name: (() => { const owner = ownerOf(w, analyses); return owner ? owner.name || "Untitled" : "A tool test"; })(),
        current: w.id === run!.id })) } : undefined,
    };
  });
  const needing = analyses.map((d) => ({ draft: d, reasons: needsOf(d, runOf(d), kinds) })).filter((n) => n.reasons.length);
  const chosen = rows.find((r) => r.draft.id === selected);

  return (
    <div className="overflow-auto">
      <RailControls label="Recent">
        <ul className="list-none m-0 p-0 flex flex-col">
          {analyses.slice(0, 6).map((d) => (
            <li key={d.id}>
              <Link to={analysisAddress(d.id)}
                    className="flex flex-col px-[10px] py-[6px] rounded-control no-underline hover:bg-surface-2">
                <span className="text-[13px] font-medium text-ink truncate">{d.name || "Untitled"}</span>
                <span className="text-[12px] text-ink-3 truncate">{dataLine(d)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </RailControls>
      <div className="page">
        <h1 className="sr-only">Home</h1>
        {/* Not before the places are known: until then a run's place is only its raw name. */}
        {(runners.data || runners.error || runs.error) && (
          <Places places={places} drafts={analyses} kinds={kinds} away={!!runs.error}
                  worker={worker} />
        )}
        <Ask starters={[]} inputRef={bar} />
        {/* Beside the list on a wide screen; on a phone *Needs you* goes above it and the rest after. */}
        <div className="grid gap-x-[18px] gap-y-3 items-start [grid-template-areas:'needs'_'list'_'rest']
                        lg:[grid-template-areas:'list_needs'_'list_rest'] lg:[grid-template-columns:minmax(0,1fr)_400px]
                        lg:[grid-template-rows:auto_1fr]">
          <div className="[grid-area:list] min-w-0">
            <Analyses rows={rows} selected={chosen ? selected : null} onSelect={select} pinned={pinned} onPin={toggle}
                      onDownload={(id) => { setSelected(id); setDownload(true); }} />
          </div>
          {chosen ? (
            <div className="[grid-area:needs] lg:row-span-2">
              <Preview row={chosen} run={runOf(chosen.draft)} places={places} kinds={kinds} download={download}
                       onClose={() => select(null)} />
            </div>
          ) : (
            <>
              <div className="[grid-area:needs] min-w-0 flex flex-col gap-3"><SetupCard /><NeedsYou needing={needing} /></div>
              <div className="[grid-area:rest] min-w-0"><Overview drafts={analyses} runs={board} kinds={kinds} /></div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
