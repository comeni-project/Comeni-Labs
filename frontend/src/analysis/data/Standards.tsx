import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { get, post } from "../../api/client";
import type { components } from "../../api/schema";
import { Panel } from "../../ui/Panel";
import type { AnalysisData } from "./types";
import { bytes } from "../../format";

type Standards = components["schemas"]["Standards"];
type Standard = components["schemas"]["StandardView"];

const BUTTON = "h-[30px] px-3 rounded-control border border-line-2 bg-surface text-[12.5px] cursor-pointer disabled:cursor-default";

/** **Standard references** (#514): a genome and its annotation from one release, downloaded once
 *  for this machine and used only once every file matched its checksum. Off until someone switches
 *  downloads on in Settings; off, the panel says so and nothing reaches the internet. */
export function Standards({ data, onUse, busy = false }: {
  data: AnalysisData; onUse: (set: string) => void; busy?: boolean;
}) {
  const client = useQueryClient();
  // Sets this page asked for. The worker starts a moment after the request, and the folder is the
  // only state, so a set reads absent until then: keep following it until it is ready or failed.
  const [asked, setAsked] = useState<ReadonlySet<string>>(new Set());
  const settled = (s: Standard) => s.status.state === "ready" || s.status.state === "failed";
  const standards = useQuery({
    queryKey: ["standard-references"],
    queryFn: () => get<Standards>("/data/standards"),
    // Followed while a download runs, so its bar moves and Use appears when it is verified.
    refetchInterval: (query) => (query.state.data?.sets?.some((s) => s.status.state === "downloading"
      || (asked.has(s.set) && !settled(s))) ? 2000 : false),
  });
  const download = useMutation({
    mutationFn: (set: string) => post<Standard>(`/data/standards/${encodeURIComponent(set)}/download`, {}),
    onMutate: (set) => setAsked((was) => new Set([...was, set])),
    onSettled: () => void client.invalidateQueries({ queryKey: ["standard-references"] }),
  });
  const sets = standards.data?.sets ?? [];
  const used = new Set(data.references.map((r) => r.path));

  return (
    <Panel title="Standard references" hint={standards.data && !standards.data.enabled ? "off" : undefined}>
      <div className="flex flex-col gap-3 px-5 pb-4 text-[12.5px] text-ink-2 leading-[1.5]">
        {standards.isPending ? <p className="m-0">Reading what the registry offers…</p>
          : standards.error ? <p role="alert" className="m-0 text-needs-you-ink">The standard references could not be read.</p>
          : !sets.length ? <p className="m-0">This registry offers no standard references yet.</p>
          : <>
            {!standards.data?.enabled && (
              <p className="m-0">
                Downloads are off on this installation. Switch on{" "}
                <Link to="/settings#registry" className="text-now-ink font-semibold no-underline">Download standard references</Link>{" "}
                in Settings, or put the files under your data folder and choose them above.
              </p>
            )}
            <ul className="list-none m-0 p-0 flex flex-col gap-3">
              {sets.map((s) => (
                <Row key={s.set} standard={s} starting={asked.has(s.set) && s.status.state === "absent" && !download.error}
                     enabled={!!standards.data?.enabled && standards.data.available}
                     inUse={s.files.every((f) => f.path && used.has(f.path))} busy={busy || download.isPending}
                     onDownload={() => download.mutate(s.set)} onUse={() => onUse(s.set)} />
              ))}
            </ul>
            {download.error && <p role="alert" className="m-0 text-needs-you-ink">{download.error.message}</p>}
          </>}
      </div>
    </Panel>
  );
}

function Row({ standard, starting, enabled, inUse, busy, onDownload, onUse }: {
  standard: Standard; starting: boolean; enabled: boolean; inUse: boolean; busy: boolean;
  onDownload: () => void; onUse: () => void;
}) {
  const { status } = standard;
  const share = status.total ? Math.min(100, Math.round((100 * (status.done ?? 0)) / status.total)) : 0;
  return (
    <li aria-label={standard.label} className="flex flex-col gap-[6px] border-t border-line-soft pt-3 first:border-0 first:pt-0">
      <div className="flex items-baseline gap-2 flex-wrap">
        <span className="text-[13px] font-medium text-ink">{standard.label}</span>
        <span className="text-ink-3">{bytes(standard.size)} to download</span>
      </div>
      <span className="text-ink-3">{standard.files.map((f) => f.name).join(" · ")}</span>
      <span className="text-ink-3">{standard.files[0]?.licence}</span>
      {starting ? <span className="text-ink-3">Starting…</span>
      : status.state === "downloading" ? (
        <div className="flex items-center gap-2">
          <div role="progressbar" aria-label={`Downloading ${standard.label}`} aria-valuenow={share} aria-valuemin={0} aria-valuemax={100}
               className="h-[4px] flex-1 rounded-full bg-surface-2 overflow-hidden">
            <div className="h-full bg-now" style={{ width: `${share}%` }} />
          </div>
          <span className="text-ink-3 tabular-nums">{share}%</span>
        </div>
      ) : status.state === "ready" ? (
        inUse ? <span className="text-done-ink font-semibold">In use · checksums matched</span>
          : <button type="button" className={`${BUTTON} self-start text-now-ink`} disabled={busy} onClick={onUse}>Use in this analysis</button>
      ) : (
        <>
          {status.state === "failed" && <p role="alert" className="m-0 text-needs-you-ink">{status.why}</p>}
          <button type="button" className={`${BUTTON} self-start text-now-ink`} disabled={!enabled || busy} onClick={onDownload}>
            {status.state === "failed" ? "Retry" : "Download"}
          </button>
        </>
      )}
    </li>
  );
}
