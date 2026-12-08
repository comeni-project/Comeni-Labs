import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";

import { post as toWiener } from "../../wiener/api/client";
import { ago } from "../../preferences/Runners";
import { bytes } from "../data/values";
import { type Copies, type Params, type Runner, usable, useCopies } from "./runners";

export { type Runner, useChosenRunner, useRunners } from "./runners";

const KIND: { [kind: string]: string } = { awsbatch: "AWS Batch", azurebatch: "Azure Batch", ssh: "Cluster over SSH" };
/** What the place does with the data, in one line, as the menu and the panel say it. */
function doesLine(runner: Runner, copies?: Copies): string {
  const fetched = copies?.downloads ? ` · downloads ${downloads(copies.downloads)}` : "";
  if (runner.kind === "local") return `Steps run here · nothing leaves this machine${fetched}`;
  if (!copies) return "Counting what would be copied…";
  const copied = copies.files ? `copies ${copies.files} ${copies.files === 1 ? "file" : "files"} (${bytes(copies.bytes)})` : "copies nothing";
  const line = copies.in_place ? `Reads ${copies.in_place} in place, ${copied}` : copied.charAt(0).toUpperCase() + copied.slice(1);
  return line + fetched;
}

function downloads(n: number): string {
  return `${n} cloud ${n === 1 ? "file" : "files"}`;
}

/** Where a place cannot read the bucket itself, Nextflow fetches each cloud file through a signed
 *  link (#651) into the run's work folder; the link expires, and the copy goes with the run. */
function downloadsFact(n: number): string {
  return `${n} cloud ${n === 1 ? "file is" : "files are"} downloaded into this run's work folder through links that last 7 days, and deleted with the run.`;
}

function statusOf(runner: Runner): { text: string; tone: "ok" | "bad" | "quiet" } {
  const problems = runner.problems ?? [];
  if (runner.kind === "local") return { text: "Ready", tone: "ok" };
  if (problems.length) return { text: `${problems[0]} · fix it in Settings`, tone: "bad" };
  if (!runner.checked_at) return { text: "Not checked yet", tone: "quiet" };
  return { text: `Checked ${ago(runner.checked_at)}`, tone: "ok" };
}
const TONE = { ok: "text-done-ink", bad: "text-needs-you-ink", quiet: "text-ink-3" };

/** **Run on … ▾** (#618, board *Choosing where a run goes*, option C): the run button names
 *  where the run goes, and its menu chooses. Each place says what it does with the data and its
 *  last check; one that cannot be used now stays listed, greyed out, with why. */
export function RunOn({ runners, unusable, chosen, onChoose, onRun, disabled, sending, params }: {
  runners: Runner[]; unusable: { name: string; why: string[] }[]; chosen: string;
  onChoose: (name: string) => void; onRun: () => void; disabled: boolean; sending: boolean; params: Params;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const place = runners.find((r) => r.name === chosen);
  const label = !place || place.kind === "local" ? "this machine" : place.label;
  const blocked = (useCopies(place, params).data?.cannot ?? []).length > 0;
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("mousedown", away); document.removeEventListener("keydown", esc); };
  }, [open]);
  return (
    <div ref={box} className="relative">
      <div className="flex h-[42px] rounded-button overflow-hidden shadow-raise">
        <button type="button" onClick={onRun} disabled={disabled || sending || blocked}
                className="px-[20px] border-0 bg-action text-on-action shadow-raise text-[14.5px] font-semibold cursor-pointer disabled:bg-line-soft disabled:text-ink-3 disabled:cursor-not-allowed">
          {sending ? "Starting…" : `Run on ${label}`}
        </button>
        <button type="button" aria-haspopup="listbox" aria-expanded={open} aria-label="Choose where it runs"
                onClick={() => setOpen(!open)}
                className="w-[42px] border-0 border-l border-action-edge bg-action-edge text-on-action shadow-raise cursor-pointer flex items-center justify-center">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><path d="M6 9l6 6 6-6" /></svg>
        </button>
      </div>
      {open && (
        <div role="listbox" aria-label="Where it runs"
             className="absolute right-0 top-[50px] z-20 w-[min(460px,calc(100vw-96px))] p-2 flex flex-col gap-[2px] bg-surface border border-line rounded-panel shadow-raise">
          <span className="px-[10px] pt-[6px] pb-1 text-[12px] font-semibold text-ink-3">Where it runs</span>
          {runners.map((r) => (
            <PlaceOption key={r.name} runner={r} selected={r.name === chosen} params={params}
                         onPick={() => { onChoose(r.name); setOpen(false); }} />
          ))}
          {unusable.map((u) => (
            <div key={u.name} role="option" aria-selected={false} aria-disabled="true"
                 className="flex flex-col gap-[3px] px-3 py-[10px] rounded-control bg-surface-2">
              <span className="text-[14px] font-semibold text-ink-3">{u.name}</span>
              <span className="text-[12px] text-needs-you-ink">Can't be used: {u.why[0]} · fix it in Settings</span>
            </div>
          ))}
          <Link to="/settings#running" className="mt-1 px-[10px] py-[10px] border-t border-line-soft text-[13px] font-semibold no-underline text-now-ink">
            Manage places to run in Settings
          </Link>
        </div>
      )}
    </div>
  );
}

function PlaceOption({ runner, selected, params, onPick }: {
  runner: Runner; selected: boolean; params: Params; onPick: () => void;
}) {
  const copies = useCopies(runner, params);
  const cannot = copies.data?.cannot ?? [];
  const status = cannot.length ? { text: `Can't read this data: ${cannot[0]}`, tone: "bad" as const } : statusOf(runner);
  const ok = usable(runner) && !cannot.length;
  return (
    <button type="button" role="option" aria-selected={selected} aria-disabled={!ok} disabled={!ok} onClick={onPick}
            className={`flex flex-col items-start gap-[3px] w-full px-3 py-[10px] rounded-control text-left border cursor-pointer disabled:cursor-not-allowed
                        ${selected ? "border-now-line bg-now-soft" : ok ? "border-transparent bg-surface hover:bg-hover" : "border-transparent bg-surface-2"}`}>
      <span className={`text-[14px] font-semibold ${ok ? "text-ink" : "text-ink-3"}`}>
        {runner.kind === "local" ? "This machine" : runner.label}
        {runner.kind !== "local" && <span className="font-medium text-ink-3"> · {KIND[runner.kind] ?? runner.kind}</span>}
      </span>
      <span className="text-[12.5px] text-ink-2">{doesLine(runner, copies.data)}</span>
      <span className={`text-[12px] ${TONE[status.tone]}`}>{status.text}</span>
    </button>
  );
}

/** **What happens on …**: for the chosen place, where the steps run, what is read in place, what
 *  is copied and where, and that the copies go with the run (safety audit D1, D7). */
export function WhatHappens({ runner, params, machine }: {
  runner: Runner | undefined; params: Params; machine?: { cpus: number; memory_free_gb: number };
}) {
  const client = useQueryClient();
  const copies = useCopies(runner, params);
  const check = useMutation({
    mutationFn: () => toWiener(`/api/wiener/runners/${encodeURIComponent(runner!.name)}/check`, {}),
    onSettled: () => void client.invalidateQueries({ queryKey: ["runners"] }),
  });
  if (!runner) return null;
  const local = runner.kind === "local";
  const status = statusOf(runner);
  const [where, ...on] = runner.summary.split(" · ");
  const head = runner.kind === "ssh"
    ? `Nextflow runs on ${where} and submits each step${on.length ? ` (${on.join(", ")})` : ""}.`
    : `Nextflow runs here; each step runs on ${KIND[runner.kind] ?? runner.kind} (${runner.summary}).`;
  const facts = local
    ? [machine ? `Every step runs here: ${machine.cpus} cores, ${Math.round(machine.memory_free_gb)} GB free now.` : "Every step runs here.",
       "Files on this machine are read where they are.",
       ...(copies.data?.downloads ? [downloadsFact(copies.data.downloads)] : []),
       "Results go to this run's folder."]
    : [head,
       ...(copies.data?.in_place ? [`${copies.data.in_place} ${copies.data.in_place === 1 ? "file is" : "files are"} read in place.`] : []),
       ...(copies.data?.downloads ? [downloadsFact(copies.data.downloads)] : []),
       "Results come back to this run's folder."];
  return (
    <section aria-label="What happens" className="bg-surface border border-line rounded-panel px-[18px] py-[14px] flex flex-col gap-[10px]">
      <h2 className="m-0 text-[15.5px] font-semibold text-ink">What happens on {local ? "this machine" : runner.label}</h2>
      <ul className="m-0 pl-[18px] flex flex-col gap-[6px] text-[13px] leading-[1.5] text-ink">
        {facts.map((f) => <li key={f}>{f}</li>)}
      </ul>
      {(copies.data?.cannot ?? []).length > 0 && (
        <p role="alert" className="m-0 px-3 py-[10px] rounded-control border border-needs-you-line bg-needs-you-soft text-[12.5px] text-ink leading-[1.5]">
          This place can't read this analysis's cloud data: {copies.data!.cannot[0]}. Choose another place to run.
        </p>
      )}
      {!local && !(copies.data?.cannot ?? []).length && (
        <p role="note" aria-label="What is copied" className="m-0 px-3 py-[10px] rounded-control border border-needs-you-line bg-needs-you-soft text-[12.5px] text-ink leading-[1.5]">
          {copies.data
            ? copies.data.files
              ? <>These {copies.data.files} {copies.data.files === 1 ? "file" : "files"} ({bytes(copies.data.bytes)}) will be copied to{" "}
                  <span className="font-data break-all">{copies.data.destination}</span> for this run, and deleted with it.</>
              : "Nothing is copied: every file is read in place."
            : copies.error ? "What would be copied could not be counted." : "Counting what would be copied…"}
        </p>
      )}
      {!local && (
        <span className="flex items-center gap-3 flex-wrap text-[12.5px]">
          <span className={TONE[status.tone]}>{check.isPending ? "Checking…" : status.text}</span>
          <button type="button" onClick={() => check.mutate()} disabled={check.isPending}
                  className="border-0 bg-transparent p-0 text-now-ink font-semibold cursor-pointer disabled:opacity-60">Check now</button>
          {check.error && <span role="alert" className="text-needs-you-ink">{check.error.message}</span>}
        </span>
      )}
    </section>
  );
}
