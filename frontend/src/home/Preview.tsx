import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link } from "react-router";

import { analysisAddress } from "../app/address";
import { ago } from "../format";
import { RunCanvas, drawn } from "../analysis/run/RunCanvas";
import { graphQuery, keptText, useKeptDrawing } from "../analysis/run/useRuns";
import { DownloadMenu } from "../build/living/DownloadMenu";
import { LivingCanvas } from "../build/living/LivingCanvas";
import { Loading } from "../ui/States";
import { phaseOf, type WienerKinds } from "../wiener/kinds";
import type { Row } from "./Analyses";
import type { Place } from "./places";
import { type RunRow, dataLine } from "./progress";
import { StandingBar } from "./StandingBar";

/** **The right column when an analysis is selected** (mix H): where it stands, its pipeline on
 *  Build's canvas (the latest run's own file, else the kept one), its facts and two actions. Esc
 *  goes back to the overview. */
export function Preview({ row, run, places, kinds, download, onClose }: {
  row: Row; run: RunRow | undefined; places: Place[]; kinds: WienerKinds | undefined;
  /** The row menu asked for *Download…*: the menu opens at once. */
  download: boolean;
  onClose: () => void;
}) {
  const d = row.draft;
  const name = d.name || "Untitled";
  const phase = run && phaseOf(kinds, run.phase);
  const live = phase?.ended === false;
  useEffect(() => {
    const close = (e: KeyboardEvent) => { if (e.key === "Escape" && !e.defaultPrevented) onClose(); };
    // A click anywhere but a row, this preview or an open menu clears the selection.
    const away = (e: MouseEvent) => {
      if (!(e.target as Element | null)?.closest?.("[data-keeps-selection]")) onClose();
    };
    window.addEventListener("keydown", close);
    window.addEventListener("mousedown", away);
    return () => { window.removeEventListener("keydown", close); window.removeEventListener("mousedown", away); };
  }, [onClose]);
  // A name mid-sentence: this computer is not a proper name, the others are.
  const at = run && places.find((p) => p.name === run.runner);
  const place = run && (at?.here ? "this computer" : at?.label ?? run.runner);
  // A run waiting its turn has nothing to watch yet: it opens plainly, and only a moving run or
  // finished results take the highlighted button.
  const waiting = live && phase?.tone === "waiting";
  const main = waiting ? { to: analysisAddress(d.id, "run", run!.id), words: "Open the run", plain: true }
    : live ? { to: analysisAddress(d.id, "run", run!.id), words: "Watch the run", plain: false }
    : run && phase?.tone === "done" ? { to: analysisAddress(d.id, "run", run.id), words: "Open results", plain: false }
    : { to: analysisAddress(d.id), words: "Open", plain: false };
  const facts: [string, string][] = [
    ["Samples", dataLine(d)],
    ...(d.steps ? [["Steps", String(d.steps)] as [string, string]] : []),
    ...(place ? [[waiting ? "Runs on" : live ? "Running on" : "Ran on", at?.label ?? place] as [string, string]] : []),
    ...(run ? [[waiting ? "Sent" : live ? "Started" : "Last run", ago(run.ended_at ?? run.submitted_at)] as [string, string]] : []),
    ...(d.makes?.length ? [["Makes", d.makes.join(", ")] as [string, string]] : []),
  ];
  return (
    <aside aria-label={`${name}, selected`} data-keeps-selection
           className="flex flex-col gap-3 p-[18px] rounded-panel border border-line bg-surface min-w-0">
      <div className="flex items-center justify-between">
        <span className="text-[12px] text-ink-3">Selected</span>
        <button type="button" onClick={onClose} aria-label="Close the preview"
                className="border-0 bg-transparent text-[12px] text-ink-3 cursor-pointer hover:text-ink">Esc to close</button>
      </div>
      <h2 className="m-0 text-[19px] font-semibold text-ink">{name}</h2>
      <span className="text-[12.5px] text-ink-2">{row.standing.words}{place && live ? ` · on ${place}` : ""}</span>
      <div className="h-[300px] flex flex-col rounded-control border border-line bg-canvas overflow-hidden">
        <PipelineMap row={row} run={run} live={live} />
      </div>
      <StandingBar parts={row.standing.parts} words={row.standing.words} />
      <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-[12.5px]">
        {facts.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ink-3">{k}</dt><dd className="m-0 text-ink truncate">{v}</dd>
          </div>
        ))}
      </dl>
      {/* One row, three equal buttons of one height: the main one filled, the others outlined. */}
      <div className={`mt-auto pt-2 grid gap-2 ${d.steps > 0 ? "grid-cols-3" : "grid-cols-2"}`}>
        <Link to={main.to} className={`self-start flex items-center justify-center px-3 rounded-button text-[13px] font-semibold
                                       no-underline whitespace-nowrap focus-visible:shadow-[var(--ring)]
                                       ${main.plain ? "h-[38px] border border-line-2 bg-surface text-ink hover:bg-hover"
                                                    : "h-[35px] bg-action text-on-action shadow-raise"}`}>{main.words}</Link>
        <Link to={analysisAddress(d.id, "build")}
              className="h-[38px] flex items-center justify-center px-3 rounded-button border border-line-2 bg-surface text-[13px]
                         font-semibold text-ink no-underline whitespace-nowrap hover:bg-hover">Open in Build</Link>
        {d.steps > 0 && <DownloadMenu key={String(download)} draftId={d.id} startOpen={download} full
                                      onFile={() => void saveKept(d.id)} />}
      </div>
    </aside>
  );
}

/** The latest run's own pipeline with its progress, else the kept pipeline, else a sentence. */
function PipelineMap({ row, run, live }: { row: Row; run: RunRow | undefined; live: boolean }) {
  const d = row.draft;
  const graph = useQuery({ ...graphQuery(run?.id ?? "", live), enabled: !!run });
  const kept = useKeptDrawing(d.id, d.kept && !run);
  if (!d.steps) return <Say>Nothing is built yet. Open it in Build to start.</Say>;
  if (run) {
    if (!graph.data) return <Loading what="the pipeline" />;
    return <RunCanvas draftId={d.id} runId={run.id} nodes={graph.data.nodes} inferred={graph.data.inferred}
                      samples={d.data?.samples ?? 0} live={live} selected={null} onSelect={() => {}} />;
  }
  if (!d.kept) return <Say>This pipeline has not been kept yet. Open it in Build to see it.</Say>;
  if (kept.isPending) return <Loading what="the pipeline" />;
  if (!kept.data) return <Say>The pipeline could not be drawn.</Say>;
  return <LivingCanvas {...drawn(kept.data, d.data?.samples ?? 0)} selected={null} onSelect={() => {}}
                       samples={d.data?.samples || undefined} fitOnOpen />;
}

function Say({ children }: { children: string }) {
  return <p className="m-0 h-full flex items-center justify-center p-4 text-center text-[13px] text-ink-3">{children}</p>;
}

/** *Just pipeline.yml*: the kept file itself, saved as the browser's own download. */
async function saveKept(draftId: string) {
  const url = URL.createObjectURL(new Blob([await keptText(draftId)], { type: "application/yaml" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "pipeline.yml";
  link.click();
  URL.revokeObjectURL(url);
}
