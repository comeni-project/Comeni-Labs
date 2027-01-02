import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";

import { get, put, remove as deleteAt } from "../api/client";
import { analysisAddress } from "../app/address";
import { Menu, type MenuItem } from "../ui/Menu";
import { NewAnalysis } from "./NewAnalysis";
import { type Draft, type Standing, dataLine, when } from "./progress";
import { ProgressDetail, QueueDetail, StandingBar } from "./StandingBar";

export type Row = { draft: Draft; standing: Standing; needsYou: boolean; running: boolean; ran: boolean;
  /** Its latest run: a running analysis opens there. */
  runId?: string;
  /** Its place's queue when its run waits there, in order. */
  queue?: { place: string; names: { name: string; current: boolean }[] } };
type Filter = "all" | "needs" | "running" | "inQueue" | "pinned";

/** **Every analysis, one row each** (mix H): its name and data, one bar for where it stands with
 *  words under it, when it changed, and `⋯`. Filters narrow it; pinned rows sit first in their own
 *  group. A row is selected by click or Enter, which shows it in the right column; its menu opens
 *  from right-click, `⋯`, Shift+F10 or the menu key. */
export function Analyses({ rows, selected, onSelect, onDownload, pinned, onPin }: {
  rows: Row[];
  selected: string | null;
  onSelect: (id: string | null) => void;
  onDownload: (id: string) => void;
  pinned: Set<string>;
  onPin: (id: string) => void;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [menu, setMenu] = useState<{ id: string; x: number; y: number } | null>(null);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const navigate = useNavigate();
  const client = useQueryClient();

  const counts = {
    all: rows.length,
    needs: rows.filter((r) => r.needsYou).length,
    running: rows.filter((r) => r.running).length,
    inQueue: rows.filter((r) => !!r.queue).length,
    pinned: rows.filter((r) => pinned.has(r.draft.id)).length,
  };
  const keep = (r: Row) => (filter === "all" || (filter === "needs" && r.needsYou)
    || (filter === "running" && r.running) || (filter === "inQueue" && !!r.queue) || (filter === "pinned" && pinned.has(r.draft.id)))
    && (r.draft.name || "Untitled").toLowerCase().includes(query.trim().toLowerCase());
  const shown = rows.filter(keep);
  const top = shown.filter((r) => pinned.has(r.draft.id));
  const rest = shown.filter((r) => !pinned.has(r.draft.id));

  const itemsFor = (r: Row): MenuItem[] => [
    { id: "open", label: "Open", hint: "Enter" },
    { id: "build", label: "Open in Build" },
    ...(r.draft.steps ? [{ id: "run", label: r.ran ? "Run again" : "Run" }] : []),
    { id: "rename", label: "Rename", hint: "F2" },
    { id: "pin", label: pinned.has(r.draft.id) ? "Unpin" : "Pin" },
    ...(r.draft.steps ? [{ id: "download", label: "Download…" }] : []),
    { id: "delete", label: "Delete…", danger: true },
  ];
  const choose = (id: string, action: string) => {
    setMenu(null);
    if (action === "open") navigate(analysisAddress(id));
    else if (action === "build") navigate(analysisAddress(id, "build"));
    else if (action === "run") navigate(analysisAddress(id, "run"));
    else if (action === "rename") setRenaming(id);
    else if (action === "pin") onPin(id);
    else if (action === "download") onDownload(id);
    else if (action === "delete") setDeleting(id);
  };
  const rename = async (id: string, name: string) => {
    setRenaming(null);
    const { revision } = await get<{ revision: number }>(`/pipeline/drafts/${encodeURIComponent(id)}`);
    await put(`/pipeline/drafts/${encodeURIComponent(id)}`, { name, expected_revision: revision });
    await client.invalidateQueries({ queryKey: ["drafts"] });
  };
  const remove = async (id: string) => {
    setDeleting(null);
    await deleteAt(`/pipeline/drafts/${encodeURIComponent(id)}`);
    if (selected === id) onSelect(null);
    await client.invalidateQueries({ queryKey: ["drafts"] });
  };

  // **A running analysis opens on its live run** (audit): its Data page was where nothing happens.
  const opening = (r: Row) => (r.running && r.runId ? analysisAddress(r.draft.id, "run", r.runId) : analysisAddress(r.draft.id));
  const row = (r: Row) => {
    const id = r.draft.id;
    const name = r.draft.name || "Untitled";
    const openMenu = (x: number, y: number) => setMenu({ id, x, y });
    return (
      <li key={id} className="relative" data-keeps-selection>
        <div role="button" tabIndex={0} aria-pressed={selected === id} aria-label={name}
             onClick={() => onSelect(selected === id ? null : id)}
             onDoubleClick={() => navigate(opening(r))}
             onContextMenu={(e) => { e.preventDefault(); openMenu(e.clientX, e.clientY); }}
             onKeyDown={(e) => {
               if (e.target !== e.currentTarget) return;
               if (e.key === "Enter") { e.preventDefault(); if (selected === id) navigate(opening(r)); else onSelect(id); }
               else if (e.key === " ") { e.preventDefault(); onSelect(selected === id ? null : id); }
               else if (e.key === "F2") { e.preventDefault(); setRenaming(id); }
               else if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) {
                 e.preventDefault();
                 const box = e.currentTarget.getBoundingClientRect();
                 openMenu(box.right - 220, box.top + 40);
               }
             }}
             className={`grid items-start gap-x-8 gap-y-2 -ml-[16px] px-[16px] py-[12px] rounded-control cursor-pointer outline-none
                         [grid-template-columns:minmax(0,1.5fr)_minmax(0,1fr)_112px_28px]
                         max-md:[grid-template-columns:minmax(0,1fr)_28px] focus-visible:shadow-[var(--ring)]
                         ${selected === id ? "bg-now-soft outline outline-1 outline-now-line" : "hover:bg-hover"}`}>
          <div className="min-w-0 flex flex-col gap-[2px]">
            {renaming === id ? (
              <RenameField name={r.draft.name} onDone={(next) => next === null ? setRenaming(null) : void rename(id, next)} />
            ) : (
              <span className="flex items-center gap-[7px] text-[14px] leading-[20px] font-semibold text-ink truncate">
                {name}
                {pinned.has(id) && <span aria-label="pinned" className="text-[11px] text-ink-3">●</span>}
              </span>
            )}
            <span className="text-[12px] text-ink-3 truncate">{dataLine(r.draft)}</span>
          </div>
          {/* The standing's words on the name's line and its bar on the data line, so each row reads
              as two lines across: what it is and where it stands, then its data and its progress. */}
          <div className="min-w-0 flex flex-col gap-[9px] max-md:col-span-2 max-md:row-start-2">
            <span className="text-[13px] leading-[20px] text-ink-2 truncate">{r.standing.words}</span>
            <StandingBar parts={r.standing.parts} words={r.standing.words}
                         detail={r.queue ? <QueueDetail place={r.queue.place} names={r.queue.names} />
                           : r.running ? <ProgressDetail parts={r.standing.parts} words={r.standing.words} /> : undefined} />
          </div>
          <span className="text-[12px] leading-[20px] text-ink-3 max-md:hidden">{when(r.draft.updated_at)}</span>
          <button type="button" aria-label={`${name} menu`} aria-haspopup="menu" style={{ marginTop: -4 }}
                  onClick={(e) => { e.stopPropagation(); const b = e.currentTarget.getBoundingClientRect(); openMenu(b.right - 220, b.bottom + 4); }}
                  className="w-7 h-7 rounded-control border-0 bg-transparent text-ink-3 cursor-pointer hover:bg-surface-2 hover:text-ink">
            ⋯
          </button>
        </div>
        {deleting === id && (
          <div role="alertdialog" aria-label={`Delete ${name}`}
               className="flex flex-wrap items-center gap-3 mx-[14px] mb-2 px-3 py-2 rounded-control border border-needs-you-line
                          bg-needs-you-soft text-[13px] text-ink">
            <span className="grow">Delete {name} for good? Your files stay where they are.</span>
            <button type="button" onClick={() => void remove(id)}
                    className="px-3 py-[5px] rounded-button border-0 bg-needs-you text-paper text-[12.5px] font-medium cursor-pointer">
              Delete
            </button>
            <button type="button" autoFocus onClick={() => setDeleting(null)}
                    className="px-3 py-[5px] rounded-button border border-line bg-surface text-[12.5px] text-ink cursor-pointer">
              Cancel
            </button>
          </div>
        )}
      </li>
    );
  };

  const FILTERS: [Filter, string][] = [["all", "All"], ["needs", "Needs you"], ["running", "Running"], ["inQueue", "Queued"], ["pinned", "Pinned"]];
  return (
    <section aria-label="Analyses" data-guide="home.analyses" className="flex flex-col gap-2 min-w-0">
      <header className="flex items-start gap-2 flex-wrap lg:flex-nowrap">
        <h2 className="m-0 mr-2 shrink-0 text-[17px] leading-[34px] font-semibold text-ink">Analyses</h2>
        <div role="group" aria-label="Show" className="h-[34px] shrink-0 flex items-center gap-[2px] overflow-x-auto">
          {/* Queued and Pinned only when there are some (or chosen): a zero there says nothing. */}
          {FILTERS.filter(([key]) => !(key === "inQueue" || key === "pinned") || counts[key] > 0 || filter === key).map(([key, label]) => (
            <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)}
                    className={`flex items-center gap-[5px] whitespace-nowrap px-[10px] py-[6px] rounded-full border-0 text-[12.5px]
                                cursor-pointer ${filter === key ? "bg-surface-2 text-ink font-semibold" : "bg-transparent text-ink-2 hover:text-ink"}`}>
              {label}
              <span className={`text-[11.5px] ${key === "needs" && counts.needs ? "text-measured-ink" : "text-ink-3"}`}>{counts[key]}</span>
            </button>
          ))}
        </div>
        <span className="ml-auto" />
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search analyses"
               aria-label="Search analyses"
               className="w-[180px] min-w-[96px] shrink h-[34px] px-3 rounded-control border border-line bg-surface
                          text-[12.5px] text-ink outline-none focus:shadow-[var(--ring)]" />
        <NewAnalysis look="header" />
      </header>
      <div aria-hidden className="grid gap-x-8 pl-0 pr-[16px] pt-[18px] pb-[4px] text-[11.5px] text-ink-3
                                  [grid-template-columns:minmax(0,1.5fr)_minmax(0,1fr)_112px_28px] max-md:hidden">
        <span>Analysis</span><span>Progress</span><span>Changed</span><span />
      </div>
      {top.length > 0 && <Group title="Pinned">{top.map(row)}</Group>}
      {rest.length > 0 && <Group title={top.length ? "All analyses" : null}>{rest.map(row)}</Group>}
      {!shown.length && (
        <p className="m-0 px-[14px] py-3 text-[13px] text-ink-3">
          {query ? "No analysis is called that." : filter === "needs" ? "Nothing needs you." : "None here."}
        </p>
      )}
      {menu && (() => {
        const r = rows.find((x) => x.draft.id === menu.id);
        if (!r) return null;
        return (
          <>
            <div className="fixed inset-0 z-30" data-keeps-selection onClick={() => setMenu(null)} onContextMenu={(e) => { e.preventDefault(); setMenu(null); }} />
            <div className="fixed z-40" data-keeps-selection style={{ left: Math.max(8, Math.min(menu.x, window.innerWidth - 240)),
                                                 top: Math.min(menu.y, window.innerHeight - 320) }}>
              <Menu label={`${r.draft.name || "Untitled"} menu`} items={itemsFor(r)}
                    onChoose={(action) => choose(menu.id, action)} onClose={() => setMenu(null)} />
            </div>
          </>
        );
      })()}
    </section>
  );
}

function Group({ title, children }: { title: string | null; children: React.ReactNode }) {
  return (
    <div className="flex flex-col">
      {title && <h3 className="m-0 px-[14px] pt-[10px] pb-1 text-[12px] font-normal text-ink-3">{title}</h3>}
      <ul aria-label={title ?? "Analyses"} className="list-none m-0 p-0 flex flex-col gap-[2px]">{children}</ul>
    </div>
  );
}

/** A name typed in place: Enter keeps it, Esc leaves it. An empty name is refused here, so
 *  nothing is sent. */
function RenameField({ name, onDone }: { name: string; onDone: (name: string | null) => void }) {
  const [value, setValue] = useState(name);
  const empty = !value.trim();
  return (
    <span className="flex flex-col" onClick={(e) => e.stopPropagation()}>
      <input autoFocus value={value} aria-label="New name" aria-invalid={empty}
             onChange={(e) => setValue(e.target.value)}
             onKeyDown={(e) => {
               e.stopPropagation();
               if (e.key === "Enter" && !empty) onDone(value.trim());
               else if (e.key === "Escape") onDone(null);
             }}
             onBlur={() => onDone(null)}
             className="px-2 py-[3px] rounded-control border border-line-2 bg-surface text-[14px] font-semibold text-ink
                        outline-none focus:shadow-[var(--ring)]" />
      {empty && <span className="text-[11.5px] text-needs-you-ink">A name is needed.</span>}
    </span>
  );
}

