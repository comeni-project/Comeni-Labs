import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import type { components } from "../../api/schema";
import { get as fromWiener, post as toWiener } from "../../wiener/api/client";
import type { components as wiener } from "../../wiener/api/schema";
import { bytes } from "../data/values";

type Machine = components["schemas"]["Machine"];
type RunnersPage = wiener["schemas"]["RunnersPage"];
type Runner = wiener["schemas"]["RunnerView"];
type Copies = wiener["schemas"]["Copies"];

/** The runners a run can go to, from Wiener (#618); this machine first and always there. */
export function useRunners() {
  return useQuery({ queryKey: ["runners"], queryFn: () => fromWiener<RunnersPage>("/api/wiener/runners"), retry: false });
}

/** **Where it runs** (#618): this machine, or a runner set up in Settings → Running. A remote one
 *  says, before anything is sent, which files will be copied off this machine and where, and that
 *  they are deleted with the run (safety audit D1, D7). */
export function Where({ runners, chosen, onChoose, params, machine }: {
  runners: Runner[]; chosen: string; onChoose: (name: string) => void;
  params: Record<string, unknown> | null; machine?: Machine;
}) {
  const runner = runners.find((r) => r.name === chosen);
  const copies = useQuery({
    queryKey: ["runner-copies", chosen, params],
    queryFn: () => toWiener<Copies>(`/api/wiener/runners/${encodeURIComponent(chosen)}/copies`, { params }),
    enabled: !!runner?.remote && params !== null,
  });
  const choices = runners.length ? runners : [{ name: "local", label: "This machine", kind: "local", remote: false, destination: "" }];
  return (
    <section aria-label="Where it runs" className="bg-surface border border-line rounded-panel px-[18px] py-[14px] flex flex-col gap-[10px]">
      <h2 className="m-0 text-[15.5px] font-semibold text-ink">Where it runs</h2>
      {choices.map((r) => {
        const on = r.name === chosen;
        return (
          <label key={r.name} className={`flex gap-[10px] px-3 py-[10px] rounded-control border cursor-pointer ${on ? "border-now-line bg-now-soft" : "border-line"}`}>
            <input type="radio" name="where" checked={on} onChange={() => onChoose(r.name)} className="mt-[2px] accent-[var(--now)]" />
            <span className="flex flex-col gap-[3px] min-w-0">
              <span className="text-[13.5px] font-semibold text-ink">{r.remote ? r.label : "This machine"}</span>
              <span className="text-[12px] text-ink-2 break-words">
                {r.remote ? `Each step runs on ${r.label}; Nextflow and the results stay here`
                  : machine ? `${machine.cpus} cores · ${Math.round(machine.memory_gb)} GB memory · ${Math.round(machine.memory_free_gb)} GB free now`
                  : "Reading the machine…"}
              </span>
            </span>
          </label>
        );
      })}
      {runner?.remote && (
        <p role="note" aria-label="What is copied" className="m-0 px-3 py-[10px] rounded-control border border-needs-you-line bg-needs-you-soft text-[12.5px] text-ink">
          {copies.data
            ? <>These {copies.data.files} {copies.data.files === 1 ? "file" : "files"} ({bytes(copies.data.bytes)}) will be copied to{" "}
                <span className="font-data break-all">{copies.data.destination}</span> for this run, and deleted with it.</>
            : copies.error ? "What would be copied could not be counted." : "Counting what would be copied…"}
        </p>
      )}
      {runners.length <= 1 && (
        <span className="text-[12px] text-ink-3">
          Another place to run, such as AWS Batch, is set up in{" "}
          <Link to="/settings#running" className="text-now-ink font-semibold no-underline">Settings → Running</Link>.
        </span>
      )}
    </section>
  );
}
