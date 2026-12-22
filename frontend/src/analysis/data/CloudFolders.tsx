import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { get as fromWiener } from "../../wiener/api/client";
import type { components as wiener } from "../../wiener/api/schema";
import { Panel } from "../../ui/Panel";
import { bytes } from "../../format";

type SourcesPage = wiener["schemas"]["SourcesPage"];
type Source = wiener["schemas"]["SourceView"];
type Folder = wiener["schemas"]["Folder"];

const browse = (source: string, uri: string) =>
  `/api/wiener/sources/${encodeURIComponent(source)}/browse?uri=${encodeURIComponent(uri)}`;

/** **Cloud storage** on Data (#516): the buckets and containers set up in Settings → Running →
 *  Cloud data, browsed through Wiener, which holds their keys. A folder with files is ticked by its
 *  URI, beside the local ones, and read in place: measured from each file's first 4 MB, never
 *  downloaded. */
export function CloudFolders({ chosen, onFlip }: {
  chosen: string[]; onFlip: (uri: string, files: number) => void;
}) {
  const page = useQuery({ queryKey: ["sources"], queryFn: () => fromWiener<SourcesPage>("/api/wiener/sources"), retry: false });
  const sources = page.data?.sources ?? [];
  const unusable = page.data?.unusable ?? [];
  return (
    <Panel title="Cloud storage">
      <div className="flex flex-col gap-2 px-5 pb-4 text-[13px]">
        {page.isPending ? <p className="m-0 text-ink-3">Reading the cloud data sources…</p>
          : page.error ? <p role="alert" className="m-0 text-needs-you-ink">The run service did not answer, so cloud data cannot be listed.</p>
          : !sources.length && !unusable.length ? (
            <p className="m-0 text-ink-3 leading-[1.5]">
              No cloud data is set up. A bucket or container your data already sits in is added in{" "}
              <Link to="/settings#running" className="text-now-ink font-semibold no-underline">Settings → Running → Cloud data</Link>.
            </p>
          ) : null}
        <ul aria-label="Cloud data sources" className="list-none m-0 p-0 flex flex-col gap-1">
          {sources.map((s) => <SourceRow key={s.name} source={s} chosen={chosen} onFlip={onFlip} />)}
          {unusable.map((u) => (
            <li key={u.name} className="px-2 py-[6px] text-[12.5px] text-ink-3">
              <b className="font-semibold text-ink-2">{u.name}</b> · can't be read: {u.why[0]}
            </li>
          ))}
        </ul>
        {sources.length > 0 && <p className="m-0 text-[12px] text-ink-3">Files are read where they are, never downloaded.</p>}
      </div>
    </Panel>
  );
}

function SourceRow({ source, chosen, onFlip }: { source: Source; chosen: string[]; onFlip: (uri: string, files: number) => void }) {
  const [open, setOpen] = useState(chosen.some((c) => c.startsWith(source.uri)));
  return (
    <li className="flex flex-col">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
              className="flex items-center gap-2 px-2 py-2 rounded-control border-0 bg-transparent text-left cursor-pointer hover:bg-hover">
        <svg aria-hidden="true" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"
             style={{ transform: open ? "rotate(90deg)" : undefined }} className="text-ink-3 shrink-0"><path d="M9 6l6 6-6 6" /></svg>
        <span className="flex flex-col min-w-0">
          <span className="text-[13.5px] font-semibold text-ink">{source.label}</span>
          <span className="font-data text-[11.5px] text-ink-3 break-all">{source.uri}</span>
        </span>
      </button>
      {open && <CloudFolder source={source.name} uri={source.uri} name={source.label} depth={1} chosen={chosen} onFlip={onFlip} root />}
    </li>
  );
}

function CloudFolder({ source, uri, name, depth, chosen, onFlip, root = false }: {
  source: string; uri: string; name: string; depth: number; chosen: string[];
  onFlip: (uri: string, files: number) => void; root?: boolean;
}) {
  const [open, setOpen] = useState(root || chosen.some((c) => c.startsWith(uri) && c !== uri));
  const listing = useQuery({ queryKey: ["source-browse", source, uri], queryFn: () => fromWiener<Folder>(browse(source, uri)), retry: false });
  const files = listing.data?.files ?? [];
  const on = chosen.includes(uri);
  const size = files.reduce((n, f) => n + (f.size ?? 0), 0);
  return (
    <div className="flex flex-col">
      {!root && (
        <div className={`flex items-center gap-2 py-1 rounded-control ${on ? "bg-now-soft" : ""}`} style={{ paddingLeft: depth * 14 }}>
          {files.length > 0
            ? <input type="checkbox" checked={on} aria-label={`Use ${name}`} onChange={() => onFlip(uri, files.length)}
                     className="w-[18px] h-[18px] accent-[var(--now)] cursor-pointer shrink-0" />
            : <span className="w-[18px] shrink-0" />}
          <button type="button" aria-expanded={open} aria-label={`${open ? "Close" : "Open"} ${name}`} onClick={() => setOpen(!open)}
                  className="flex-1 min-w-0 flex items-center gap-2 border-0 bg-transparent p-1 text-left cursor-pointer text-[13px] text-ink">
            <span className="truncate font-medium">{name}</span>
            <span className="ml-auto shrink-0 text-[12px] text-ink-3">
              {listing.isPending ? "…" : files.length ? `${files.length} files · ${bytes(size)}` : (listing.data?.folders.length ? `${listing.data.folders.length} folders` : "empty")}
            </span>
          </button>
        </div>
      )}
      {root && files.length > 0 && (
        <label className={`flex items-center gap-2 py-1 rounded-control text-[13px] cursor-pointer ${on ? "bg-now-soft" : ""}`} style={{ paddingLeft: depth * 14 }}>
          <input type="checkbox" checked={on} onChange={() => onFlip(uri, files.length)} className="w-[18px] h-[18px] accent-[var(--now)]" />
          Its own {files.length} files ({bytes(size)})
        </label>
      )}
      {listing.error && <p role="alert" className="m-0 py-1 text-[12.5px] text-needs-you-ink" style={{ paddingLeft: depth * 14 }}>{listing.error.message}</p>}
      {open && (listing.data?.folders ?? []).map((f) => (
        <CloudFolder key={f.uri} source={source} uri={f.uri} name={f.name} depth={root ? depth : depth + 1} chosen={chosen} onFlip={onFlip} />
      ))}
    </div>
  );
}
