import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { Link } from "react-router";

import { get, post } from "../../api/client";
import type { components } from "../../api/schema";
import { useTypeNames } from "../../build/living/useTypeNames";
import { Panel } from "../../ui/Panel";
import { CloudFolders } from "./CloudFolders";
import { FileLocation } from "./FileLocation";
import { bytes } from "../../format";
import { ForgeOnly } from "../../forge/useForgeOn";
import { useDropZone, type Drop } from "../../home/drop";
import { cannotFind } from "../../home/useStartFromData";

type Listing = components["schemas"]["FolderListing"];
type Folder = components["schemas"]["Folder"];
type Reader = components["schemas"]["Reader"];

const tree = (path: string | null, offset = 0) => (path === null ? "/data/tree" : `/data/tree?path=${encodeURIComponent(path)}${offset ? `&file_offset=${offset}` : ""}`);
const ROW = "grid grid-cols-[44px_minmax(0,1fr)] sm:grid-cols-[44px_minmax(0,1fr)_64px_minmax(0,1.3fr)] gap-x-3 gap-y-1 items-center px-5";

/** **Data before anything is read** (board 2026-11-16): the folders under the data roots on the
 *  page, each saying what its files look like, ticked and then read together; beside them, what
 *  Comeni reads. Opening a folder lists its subfolders; a folder's own files are what a tick reads. */
export function Start({ ticked, onTick, onCancel, usedFiles = [] }: {
  ticked: string[]; onTick: (folders: string[]) => void; onCancel?: () => void;
  usedFiles?: string[];
}) {
  const roots = useQuery({ queryKey: ["data-tree", null], queryFn: () => get<Listing>(tree(null)) });
  const [chosen, setChosen] = useState<string[]>(ticked);
  const [find, setFind] = useState("");
  const [files, setFiles] = useState<Record<string, number>>({});
  const flip = (folder: Folder) => {
    setFiles((f) => ({ ...f, [folder.path]: folder.files }));
    setChosen((c) => (c.includes(folder.path) ? c.filter((p) => p !== folder.path) : [...c, folder.path].sort()));
  };
  /** A cloud folder (#516), ticked by its URI beside the local ones. */
  const flipCloud = (uri: string, count: number) => {
    setFiles((f) => ({ ...f, [uri]: count }));
    setChosen((c) => (c.includes(uri) ? c.filter((p) => p !== uri) : [...c, uri].sort()));
  };
  /** A folder holding only folders: tick or untick each folder in it that holds files. */
  const flipAll = (inside: Folder[], on: boolean) => {
    setFiles((f) => ({ ...f, ...Object.fromEntries(inside.map((c) => [c.path, c.files])) }));
    setChosen((c) => {
      const rest = c.filter((p) => !inside.some((f) => f.path === p));
      return on ? [...rest, ...inside.map((f) => f.path)].sort() : rest;
    });
  };
  /** Folders found for a drop, ticked where they lie. */
  const tickAll = (paths: string[]) => setChosen((c) => [...new Set([...c, ...paths])].sort());
  const total = chosen.reduce((n, p) => n + (files[p] ?? 0), 0);
  const rootPaths = (roots.data?.folders ?? []).map((f) => f.path);
  const only = (roots.data?.folders ?? []).length === 1;

  return (
    <div className="grid gap-[14px] items-start grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,1fr)_340px]">
      <div className="flex flex-col gap-[14px] min-w-0">
      <Panel title="Folders" guide="data.folders" hint={rootPaths.length === 1 ? <span className="font-data">in {rootPaths[0]}</span> : undefined} actions={
        <input aria-label="Find a folder" placeholder="Find a folder" value={find} onChange={(e) => setFind(e.target.value)}
               className="h-[32px] w-[220px] max-w-full px-[10px] border border-line-2 rounded-control bg-surface text-[13px] text-ink" />
      }>
        <div className={`${ROW} hidden sm:grid py-2 border-t border-line-soft text-[12px] font-semibold text-ink-3`}>
          <span /><span>Folder / file</span><span>Files / size</span><span>Looks like</span>
        </div>
        {roots.error && <p className="m-0 px-5 py-3 text-[13px] text-needs-you-ink">No data folder is set up on this installation.</p>}
        {(roots.data?.folders ?? []).map((folder) => (
          <Row key={folder.path} folder={folder} depth={0} open={only} chosen={chosen} find={find.trim().toLowerCase()} onFlip={flip} onFlipAll={flipAll} usedFiles={usedFiles} />
        ))}
        <footer className="flex flex-wrap items-center gap-3 px-5 py-[14px] border-t border-line-soft">
          <span className="text-[13px] text-ink-2">
            {chosen.length ? <><b className="text-ink">{chosen.length} {chosen.length === 1 ? "folder" : "folders"}</b>{total ? ` · ${total} files` : ""}</>
              : "Nothing ticked yet"}
          </span>
          {onCancel && (
            <button type="button" onClick={onCancel}
                    className="ml-auto h-10 px-[14px] rounded-control border border-line-2 bg-surface text-[13px] text-ink cursor-pointer">Cancel</button>
          )}
          <button type="button" disabled={!chosen.length} onClick={() => onTick(chosen)}
                  className={`${onCancel ? "" : "ml-auto "}h-10 px-[18px] rounded-control border-0 bg-action text-on-action shadow-raise text-[14px] font-semibold cursor-pointer disabled:opacity-50`}>
            Read these folders
          </button>
        </footer>
      </Panel>
      <DropArea onFound={tickAll} />
      </div>
      <div className="flex flex-col gap-[14px] min-w-0">
        <Readers />
        <CloudFolders chosen={chosen} onFlip={flipCloud} />
      </div>
    </div>
  );
}

function Row({ folder, depth, open: startOpen, chosen, find, onFlip, onFlipAll, usedFiles }: {
  folder: Folder; depth: number; open: boolean; chosen: string[]; find: string; onFlip: (f: Folder) => void;
  onFlipAll: (inside: Folder[], on: boolean) => void;
  usedFiles: string[];
}) {
  const typeName = useTypeNames();
  const selectionId = useId();
  // Open down to every ticked folder, so what is ticked is in sight.
  const [open, setOpen] = useState(startOpen || chosen.some((p) => p.startsWith(`${folder.path}/`)));
  const [fileOffset, setFileOffset] = useState(0);
  // A folder holding only folders lists them to be ticked together, open or not.
  const holder = folder.files === 0 && folder.folders > 0;
  const inside = useQuery({ queryKey: ["data-tree", folder.path, fileOffset], queryFn: () => get<Listing>(tree(folder.path, fileOffset)), enabled: open || holder });
  const withFiles = (inside.data?.folders ?? []).filter((c) => c.files > 0);
  const allOn = withFiles.length > 0 && withFiles.every((c) => chosen.includes(c.path));
  const someOn = !allOn && withFiles.some((c) => chosen.includes(c.path));
  const on = chosen.includes(folder.path);
  const shown = !find || folder.name.toLowerCase().includes(find);
  const looks = folder.looks_like ?? [];
  return (
    <>
      {shown && (
        <div className={`${ROW} min-h-[52px] py-[4px] border-t border-line-soft ${on ? "bg-now-soft" : ""}`}>
          {folder.files > 0
            ? <label className="relative grid place-items-center w-[44px] h-[44px] rounded-control cursor-pointer hover:bg-hover">
                <input id={selectionId} type="checkbox" checked={on} aria-label={`Use ${folder.name}`} onChange={() => onFlip(folder)}
                       className="appearance-none m-0 w-[22px] h-[22px] rounded-xs border-2 border-ink-3 bg-surface
                                  checked:bg-now checked:border-now cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-now" />
                {on && <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none"
                            stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"
                            className="absolute pointer-events-none text-surface"><path d="m5 12 4 4 10-10" /></svg>}
              </label>
            : holder && withFiles.length > 0
            ? <label className="relative grid place-items-center w-[44px] h-[44px] rounded-control cursor-pointer hover:bg-hover">
                <input type="checkbox" checked={allOn} aria-checked={someOn ? "mixed" : allOn} aria-label={`Use ${folder.name} and the folders in it`}
                       onChange={() => onFlipAll(withFiles, !allOn)}
                       className={`appearance-none m-0 w-[22px] h-[22px] rounded-xs border-2 cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-now
                                   ${allOn ? "bg-now border-now" : someOn ? "bg-now-soft border-now" : "bg-surface border-ink-3"}`} />
                {(allOn || someOn) && <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none"
                            stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"
                            className={`absolute pointer-events-none ${allOn ? "text-surface" : "text-now-ink"}`}><path d={allOn ? "m5 12 4 4 10-10" : "M6 12h12"} /></svg>}
              </label>
            : <span />}
          <span className="flex items-center gap-2 min-w-0" style={{ paddingLeft: depth * 20 }}>
            {folder.folders > 0 || folder.files > 0 ? (
              <button type="button" aria-label={`${open ? "Close" : "Open"} ${folder.name}`} aria-expanded={open} onClick={() => setOpen(!open)}
                      className="w-[32px] h-11 shrink-0 grid place-items-center border-0 rounded-control bg-transparent text-ink-3 hover:bg-hover cursor-pointer">
                <svg aria-hidden="true" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"
                     style={{ transform: open ? "rotate(90deg)" : undefined }}><path d="M9 6l6 6-6 6" /></svg>
              </button>
            ) : <span className="w-5" />}
            {folder.files > 0 ? (
              <label htmlFor={selectionId} className={`flex-1 min-w-0 truncate py-[12px] text-[13.5px] font-semibold cursor-pointer ${on ? "text-now-ink" : "text-ink"}`}>
                {folder.name}
              </label>
            ) : <span className="truncate text-[13.5px] font-semibold text-ink">{folder.name}</span>}
          </span>
          <span className="hidden sm:block text-[13px] text-ink-2">{folder.files}</span>
          <span className="col-start-2 sm:col-start-auto flex flex-wrap gap-[6px]">
            {looks.length ? looks.map((l) => (
              <span key={l.type_id} className="px-2 py-[2px] rounded-xs border border-line bg-surface-2 text-[12px] text-ink-2">
                {l.count === 1 ? typeName(l.type_id) : `${l.count} · ${typeName(l.type_id)}`}
              </span>
            )) : <span className="text-[12px] text-ink-3">{folder.files ? "nothing Comeni reads yet" : folder.folders ? `${folder.folders} folders` : "empty"}</span>}
          </span>
        </div>
      )}
      {open && (inside.data?.folders ?? []).map((child) => (
        <Row key={child.path} folder={child} depth={depth + 1} open={false} chosen={chosen} find={find} onFlip={onFlip} onFlipAll={onFlipAll} usedFiles={usedFiles} />
      ))}
      {open && inside.isPending && <p role="status" className="m-0 px-5 py-2 text-secondary text-ink-3">Loading files…</p>}
      {open && inside.isError && <p role="alert" className="m-0 px-5 py-2 text-secondary text-needs-you-ink">Could not list this folder. <button type="button" onClick={() => void inside.refetch()} className="connection-text-button">Retry</button></p>}
      {open && (inside.data?.entries ?? []).filter((file) => !find || shown || file.name.toLowerCase().includes(find)).map((file) => {
        const used = usedFiles.includes(`${folder.path}/${file.name}`);
        return <div key={file.name} data-testid="folder-file" className={`${ROW} min-h-10 py-2 border-t border-line-soft bg-surface-2`}>
          <span />
          <span className="min-w-0 flex items-center gap-2" style={{ paddingLeft: (depth + 1) * 20 + 32 }}>
            <svg aria-hidden width="14" height="16" viewBox="0 0 16 18" fill="none" stroke="currentColor" className="shrink-0 text-ink-3"><path d="M3 1h6l4 4v12H3zM9 1v5h4" /></svg>
            <FileLocation path={`${folder.path}/${file.name}`} />
          </span>
          <span className="hidden sm:block font-data text-[11px] text-ink-3">{bytes(file.size)}</span>
          <span className="col-start-2 sm:col-start-auto flex flex-wrap gap-2 text-[12px] text-ink-2">
            {used && <span className="rounded-control px-2 bg-done-soft text-done-ink">Used by this pipeline</span>}
            <span>{file.type_id ? typeName(file.type_id) : "Unrecognised format"}</span>
          </span>
        </div>;
      })}
      {open && (inside.data?.files ?? 0) > 200 && <div className="flex items-center justify-end gap-3 px-5 py-2 text-secondary text-ink-2">
        <span>Files {fileOffset + 1}–{Math.min(fileOffset + 200, inside.data!.files)} of {inside.data!.files}</span>
        <button type="button" disabled={!fileOffset} onClick={() => setFileOffset((n) => Math.max(0, n - 200))} className="connection-button">Previous</button>
        <button type="button" disabled={fileOffset + 200 >= inside.data!.files} onClick={() => setFileOffset((n) => n + 200)} className="connection-button">Next</button>
      </div>}
    </>
  );
}

/** **Data types** (board row 06): what Comeni recognises, as a search, so the list still works when
 *  imports add hundreds; six shown at a time. From the readers (their extensions) and the
 *  reference types. */
function Readers() {
  const typeName = useTypeNames();
  const readers = useQuery({ queryKey: ["data-readers"], queryFn: () => get<Reader[]>("/data/readers") });
  const references = useQuery({ queryKey: ["reference-types"], queryFn: () => get<string[]>("/data/reference-types") });
  const [find, setFind] = useState("");
  const all = [
    ...(readers.data ?? []).filter((r) => r.by === "code").map((r) => ({
      id: r.type_id, name: typeName(r.type_id),
      ext: `${r.extensions.join(" ")}${r.compressed.length ? `, and ${r.compressed.join(" ")}` : ""}`,
    })),
    ...(references.data ?? []).filter((t) => !(readers.data ?? []).some((r) => r.type_id === t))
      .map((t) => ({ id: t, name: typeName(t), ext: "" })),
  ];
  const q = find.trim().toLowerCase();
  const hits = all.filter((t) => !q || `${t.name} ${t.id} ${t.ext}`.toLowerCase().includes(q));
  return (
    <Panel title="Data types" hint={all.length ? `${all.length} Comeni recognises` : undefined}>
      <div className="flex flex-col gap-2 px-5 pb-4">
        {readers.error && <p className="m-0 text-[12.5px] text-needs-you-ink">The data types could not be listed.</p>}
        <input type="search" aria-label="Find a type or extension" placeholder="Find a type or extension, e.g. .gtf"
               value={find} onChange={(e) => setFind(e.target.value)}
               className="h-[34px] px-[10px] border border-line-2 rounded-control bg-surface text-[13px] text-ink" />
        <ul aria-label="Data types" className="list-none m-0 p-0 flex flex-col">
          {hits.slice(0, 6).map((t) => (
            <li key={t.id} className="flex flex-col gap-[1px] py-[7px] border-t border-line-soft">
              <span className="text-[13px] font-semibold text-ink">{t.name}</span>
              <span className="font-data text-[11.5px] text-ink-3">{t.id}{t.ext ? ` · ${t.ext}` : ""}</span>
            </li>
          ))}
        </ul>
        {hits.length > 6 && <span className="text-[12px] text-ink-3">{hits.length - 6} more, narrow the search</span>}
        {all.length > 0 && hits.length === 0 && <span className="text-[12px] text-ink-3">No type matches</span>}
        <ForgeOnly><Link to="/forge" className="mt-1 text-[12.5px] font-semibold text-now-ink no-underline">Another format? Add a reader in the Forge</Link></ForgeOnly>
      </div>
    </Panel>
  );
}

type Located = { name: string; kind: "folder" | "file"; folders: string[] };

/** **Drop a folder or files to tick them where they lie** (board row 06): the browser gives names
 *  and sizes, `POST /data/locate` finds them under the data folders, and they are ticked; nothing is
 *  sent but names and sizes. A name found in two places asks which; one found nowhere says so. */
function DropArea({ onFound }: { onFound: (folders: string[]) => void }) {
  const [said, setSaid] = useState<string | null>(null);
  const [choose, setChoose] = useState<{ found: string[]; folders: string[] } | null>(null);
  const take = async (drop: Drop) => {
    setSaid(null); setChoose(null);
    let found: Located[];
    try {
      found = (await post<{ items: Located[] }>("/data/locate", { items: drop.items })).items;
    } catch (error) {
      return setSaid((error as Error).message);
    }
    const missing = found.filter((f) => !f.folders.length).map((f) => f.name);
    if (missing.length) return setSaid(cannotFind(missing));
    const twice = found.find((f) => f.folders.length > 1);
    const once = found.filter((f) => f.folders.length === 1).map((f) => f.folders[0]);
    if (twice) return setChoose({ found: once, folders: twice.folders });
    onFound(once);
  };
  const { over, zone } = useDropZone((drop) => void take(drop));
  return (
    <div className="flex flex-col gap-2">
      <div data-testid="drop-area" data-over={over ? "true" : undefined} {...zone}
           className={`flex items-center justify-center gap-[10px] h-16 rounded-panel border-2 border-dashed text-[13.5px] font-semibold transition-colors
                       ${over ? "border-now bg-now-soft text-now-ink" : "border-line-2 text-ink-2"}`}>
        <svg aria-hidden width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
             className={`transition-transform ${over ? "translate-y-[3px]" : ""}`}><path d="M12 4v12M6 10l6 6 6-6M5 20h14" /></svg>
        {over ? "Let go to tick where it is" : "Drop a folder or files here"}
      </div>
      {said && <p role="alert" className="m-0 text-[12.5px] text-needs-you-ink">{said}</p>}
      {choose && (
        <div role="group" aria-label="Which folder" className="flex flex-wrap items-center gap-2 text-[12.5px] text-ink-2">
          Found in two places:
          {choose.folders.map((f) => (
            <button key={f} type="button" onClick={() => { onFound([...choose.found, f]); setChoose(null); }}
                    className="h-[30px] px-[10px] rounded-control border border-line-2 bg-surface font-data text-[12px] text-ink cursor-pointer hover:bg-surface-2">
              {f}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
