import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { get, post, put } from "../api/client";
import type { components } from "../api/schema";
import { useSend } from "../analysis/run/useSend";
import { bytes } from "../format";

type ExampleData = components["schemas"]["ExampleDataView"];

type Phase =
  | { at: "closed" }
  | { at: "offer" }
  | { at: "downloading" }
  | { at: "running" }
  | { at: "sent"; run: string }
  | { at: "failed"; why: string };

const POLL = 1000;

/** **Run the example** (onboarding spec, stop 7): a window that downloads the example's test data
 *  into the references folder, ticks it as the example's data, adds its genome and annotation as
 *  references, and sends the run as the New run page does. It wraps the stop's Next button: where
 *  the data cannot be downloaded here (no references folder), the plain Next is all there is. */
export function RunExample({ example, next, children }: {
  example: string;
  /** The tour's Next, told the run's id when there is one. */
  next: (more?: { exampleRun?: string }) => void;
  children: ReactNode;
}) {
  const client = useQueryClient();
  const data = useQuery({ queryKey: ["example-data"], queryFn: () => get<ExampleData>("/onboarding/example/data") });
  const sending = useSend(example, { keep: true });
  const [phase, setPhase] = useState<Phase>({ at: "closed" });
  if (!data.data?.offered) return <>{children}</>;
  const view = data.data;
  const failedBefore = view.status.state === "failed" ? view.status.why ?? "the download failed" : null;

  const open = () => setPhase(failedBefore ? { at: "failed", why: failedBefore } : { at: "offer" });

  const run = async () => {
    try {
      setPhase({ at: "downloading" });
      let now = view.status.state === "ready" ? view : await post<ExampleData>("/onboarding/example/data", {});
      while (now.status.state === "downloading" || now.status.state === "absent") {
        await new Promise((r) => setTimeout(r, POLL));
        now = await get<ExampleData>("/onboarding/example/data");
        client.setQueryData(["example-data"], now);
      }
      if (now.status.state !== "ready" || !now.folder) throw new Error(now.status.why ?? "the download did not finish");
      setPhase({ at: "running" });
      const at = encodeURIComponent(example);
      const mine = await get<{ folders: string[]; references: { path?: string | null }[] }>(`/data/${at}`);
      await put(`/data/${at}/folders`, { folders: [...new Set([...mine.folders, now.folder])] });
      const have = new Set(mine.references.map((r) => r.path));
      for (const [name, type_id] of [["genome.fasta", "genome.fasta"], ["genes.gtf", "annotation.gtf"]] as const) {
        const path = `${now.folder}/${name}`;
        if (!have.has(path)) await post(`/data/${at}/references`, { path, type_id });
      }
      // The ticked folder is scanned in the background: send once it has settled.
      for (let state = ""; ; ) {
        state = (await get<{ state: string }>(`/data/${at}`)).state;
        if (state !== "scanning") break;
        await new Promise((r) => setTimeout(r, POLL));
      }
      const accepted = await sending.send();
      setPhase({ at: "sent", run: accepted.run_id });
    } catch (failed) {
      setPhase({ at: "failed", why: failed instanceof Error ? failed.message : String(failed) });
    }
  };

  const downloaded = view.status.state === "ready" ? view.size : view.status.done ?? 0;
  return (
    <>
      <button type="button" onClick={open} className={NEXT}>Run the example…</button>
      {phase.at !== "closed" && (
        <div className="fixed inset-0 z-[70] bg-[var(--scrim)] flex items-start justify-center pt-[22vh] px-4">
          <div role="dialog" aria-modal="true" aria-label="Run the example?"
               className="w-[min(480px,100%)] p-[22px] rounded-panel bg-surface shadow-e3 flex flex-col gap-3 text-ink">
            <h2 className="m-0 text-[17px] font-semibold">Run the example?</h2>
            {phase.at === "offer" && (
              <>
                <p className="m-0 text-[13.5px] leading-[1.55] text-ink-2">
                  Comeni will download a small RNA-seq test dataset from nf-core into its references folder. Then it
                  runs the pipeline on this computer, downloading each tool the first time it is used.
                </p>
                <dl className="m-0 grid grid-cols-[110px_1fr] gap-y-[6px] text-[13px]">
                  <dt className="text-ink-3">Download</dt><dd className="m-0">{bytes(view.size)}</dd>
                  <dt className="text-ink-3">Run time</dt>
                  <dd className="m-0">{view.minutes > 0 ? `About ${view.minutes} ${view.minutes === 1 ? "minute" : "minutes"} on ${view.measured_on}` : "Not measured yet"}</dd>
                </dl>
                <p className="m-0 text-[12.5px] text-ink-3">You can skip this and run your own data later.</p>
                {sending.error && <p role="alert" className="m-0 text-[12.5px] text-needs-you-ink">Not ready to run: {sending.error}</p>}
                <span className="flex gap-2 pt-1">
                  <button type="button" onClick={() => void run()} className={PRIMARY}>Download and run</button>
                  <button type="button" onClick={() => setPhase({ at: "closed" })} className={SECONDARY}>Not now</button>
                </span>
              </>
            )}
            {(phase.at === "downloading" || phase.at === "running" || phase.at === "sent") && (
              <>
                <Line name="Test data" state={phase.at === "downloading" ? `${bytes(downloaded)} of ${bytes(view.size)}` : "downloaded"}
                      tone={phase.at === "downloading" ? "now" : "done"} />
                <Line name="The run" state={phase.at === "sent" ? "started" : phase.at === "running" ? "starting" : "waiting"}
                      tone={phase.at === "sent" ? "now" : "waiting"} />
                <p className="m-0 text-[12.5px] text-ink-3">You can leave this page. The run also shows on Home.</p>
                {phase.at === "sent" && (
                  <span className="flex gap-2 pt-1">
                    <button type="button" onClick={() => next({ exampleRun: phase.run })} className={PRIMARY}>Go on to the run</button>
                  </span>
                )}
              </>
            )}
            {phase.at === "failed" && (
              <>
                <p role="alert" className="m-0 text-[13.5px] leading-[1.55] text-needs-you-ink">It did not work: {phase.why}.</p>
                <span className="flex gap-2 pt-1">
                  <button type="button" onClick={() => next()} className={PRIMARY}>Go on without the run</button>
                  <button type="button" onClick={() => setPhase({ at: "closed" })} className={SECONDARY}>Close</button>
                </span>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}

/** Stop 7's wrap: the example's id from the tour's context. */
export function RunExampleStop({ context, next, children }: {
  context: { example?: string }; next: (more?: { exampleRun?: string }) => void; children: ReactNode;
}) {
  if (!context.example) return <>{children}</>;
  return <RunExample example={context.example} next={next}>{children}</RunExample>;
}

function Line({ name, state, tone }: { name: string; state: string; tone: "now" | "done" | "waiting" }) {
  const dot = tone === "done" ? "bg-done" : tone === "now" ? "bg-now" : "bg-line-2";
  return (
    <span className="flex items-center gap-[10px] text-[13.5px]">
      <span aria-hidden className={`w-2 h-2 rounded-full ${dot}`} />
      <span className="flex-1">{name}</span>
      <span className="text-[12.5px] text-ink-3">{state}</span>
    </span>
  );
}

const NEXT = "h-[32px] px-3 rounded-control text-[13px] font-semibold cursor-pointer whitespace-nowrap border border-coach-accent bg-coach-accent text-coach";
const PRIMARY = "h-[32px] px-3 rounded-control border-0 bg-action text-on-action shadow-raise text-[13px] font-semibold cursor-pointer";
const SECONDARY = "h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[13px] font-semibold text-ink cursor-pointer hover:bg-surface-2";
