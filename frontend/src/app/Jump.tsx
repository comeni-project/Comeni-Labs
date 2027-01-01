import { useQuery } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link, useNavigate } from "react-router";

import { get } from "../api/client";
import type { components } from "../api/schema";
import { lookOf } from "../ui/tones";
import { phaseOf, useWienerKinds } from "../wiener/kinds";
import { get as fromWiener } from "../wiener/api/client";
import type { components as wiener } from "../wiener/api/schema";
import { jumpTargets, type Target, type ToolRow } from "./jump";

type DraftsPage = components["schemas"]["DraftsPage"];

/** The shortcut as this platform says it: ⌘K on a Mac, Ctrl K elsewhere. */
const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || "");
const SHORTCUT = MAC ? "⌘K" : "Ctrl K";
type RunsPage = wiener["schemas"]["RunsPage"];

/** Jump to a pipeline or run: a row in the rail, and ⌘K (Ctrl+K) from anywhere, even a field.
 *
 * The two lists are the ones Home reads, under the same query keys, so the cache is shared and
 * nothing new is asked of either server. Wiener may not answer; the pipelines are still listed. */
export function Jump({ mini = false }: { mini?: boolean }) {
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);


  // Focus goes back where it was when the palette opened — the field you were typing in, or
  // this button — and to the button if that place has gone.
  const before = useRef<HTMLElement | null>(null);
  const isOpen = useRef(false);
  const show = () => {
    if (isOpen.current) return;
    isOpen.current = true;
    before.current = document.activeElement as HTMLElement | null;
    setOpen(true);
  };
  const close = () => {
    isOpen.current = false;
    setOpen(false);
    const back = before.current;
    (back && back.isConnected && back !== document.body ? back : opener.current)?.focus();
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && !event.shiftKey && !event.altKey
          && event.key.toLowerCase() === "k") {
        event.preventDefault();
        show();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  // `show` reads only refs and a state setter, so the first render's copy stays correct.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <button
        ref={opener}
        type="button"
        onClick={show}
        aria-label="Search"
        title={mini ? `Jump to a pipeline or run (${SHORTCUT})` : undefined}
        className={`flex items-center gap-[11px] w-full rounded-control border-0 bg-transparent text-ink-2
                    text-[13px] cursor-pointer hover:bg-surface-2 hover:text-ink transition-colors
                    ${mini ? "w-10 h-10 mx-auto justify-center" : "px-[10px] py-[7px]"}`}
      >
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor"
             strokeWidth="1.6" strokeLinecap="round" className="shrink-0">
          <circle cx="7" cy="7" r="5" />
          <path d="M11 11l3.5 3.5" />
        </svg>
        {!mini && <span>Search</span>}
        {!mini && <kbd className="ml-auto font-data text-[11px] px-[6px] rounded-xs border border-line-2
                                  bg-paper text-ink-3">{SHORTCUT}</kbd>}
      </button>
      {/* In `body`, last: the settings overlay comes after the rail in the page, so a palette
          drawn inside it would sit underneath it. */}
      {open && createPortal(<Palette onClose={close} />, document.body)}
    </>
  );
}

function Palette({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const listId = useId();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  const drafts = useQuery({ queryKey: ["drafts"], queryFn: () => get<DraftsPage>("/pipeline/drafts") });
  const runs = useQuery({
    queryKey: ["runs", "board"],
    queryFn: () => fromWiener<RunsPage>("/api/runs?limit=25"),
    retry: false,
  });

  const typed = query.trim();
  const catalogue = useQuery({
    queryKey: ["jump-tools", typed],
    queryFn: () => get<{ rows: ToolRow[] }>(`/forge/catalogue?${new URLSearchParams({ q: typed, limit: "20", sort: "best" }).toString()}`),
    enabled: typed.length >= 2,
    retry: false,
  });
  const vocabulary = useQuery({
    queryKey: ["authoring-vocabulary"],
    queryFn: () => get<{ names: Record<string, string> }>("/pipeline/authoring/vocabulary"),
    staleTime: Infinity,
    retry: false,
  });
  const kinds = useWienerKinds().data;
  const found = jumpTargets(query, drafts.data?.drafts ?? [], runs.data?.runs ?? [], kinds,
                            { tools: typed.length >= 2 ? catalogue.data?.rows ?? [] : [], names: vocabulary.data?.names ?? {} });
  const options = [...found.pipelines, ...found.runs, ...found.tools, ...found.types];
  const current = Math.min(active, Math.max(0, options.length - 1));

  // The page behind stays put while the palette is open, as under the settings overlay.
  useEffect(() => {
    const was = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = was; };
  }, []);

  const activeId = options[current] ? `${listId}-${options[current].kind}-${options[current].id}` : null;
  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView?.({ block: "nearest" });
  }, [activeId]);

  const go = (target: Target) => {
    onClose();
    navigate(target.to);
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "Escape") {
      // Marked as used, so the settings overlay behind this does not close on the same press.
      event.preventDefault();
      event.stopPropagation();
      onClose();
    } else if (event.key === "Tab") {
      // The field is the only thing to focus, so focus stays in it while the palette is open.
      event.preventDefault();
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive(Math.max(0, Math.min(current + 1, options.length - 1)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive(Math.max(current - 1, 0));
    } else if (event.key === "Enter" && options[current]) {
      event.preventDefault();
      go(options[current]);
    }
  };

  const optionId = (t: Target) => `${listId}-${t.kind}-${t.id}`;
  const row = (t: Target) => {
    const index = options.indexOf(t);
    return (
      <div
        key={optionId(t)}
        id={optionId(t)}
        role="option"
        aria-selected={index === current}
        onMouseEnter={() => setActive(index)}
        onClick={() => go(t)}
        className={`flex items-baseline gap-3 px-3 py-2 rounded-control cursor-pointer
                    ${index === current ? "bg-now-soft" : ""}`}
      >
        <span className={`truncate ${t.kind === "pipeline" ? "font-data text-body text-ink" : "text-body text-ink"}`}>
          {t.label}
        </span>
        <span className="ml-auto shrink-0 text-secondary"
              style={{ color: lookOf(t.phase ? phaseOf(kinds, t.phase) : undefined).ink }}>
          {t.detail}
        </span>
        {t.when && (
          <time dateTime={t.when} className="shrink-0 text-secondary text-ink-3 tnum">
            {new Date(t.when).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}
          </time>
        )}
      </div>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-center items-start pt-[12vh] px-4"
         style={{ background: "var(--scrim)" }}
         onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label="Search" onKeyDown={onKeyDown}
           className="w-full max-w-[560px] rounded-panel border border-line bg-surface shadow-e3 overflow-hidden">
        <input
          autoFocus
          role="combobox"
          aria-expanded="true"
          aria-controls={listId}
          aria-activedescendant={options[current] ? optionId(options[current]) : undefined}
          aria-label="Search for an analysis, run, tool or data type"
          placeholder="Search analyses, runs, tools and data types"
          value={query}
          onChange={(event) => { setQuery(event.target.value); setActive(0); }}
          className="w-full px-4 py-3 text-heading bg-surface text-ink border-0 border-b border-line
                     outline-none"
        />
        <div id={listId} role="listbox" aria-label="Results" className="m-0 p-2 max-h-[60vh] overflow-y-auto">
          {found.pipelines.length > 0 && (
            <div role="group" aria-labelledby={`${listId}-pipelines`}>
              <div id={`${listId}-pipelines`} className="px-3 pt-2 pb-1 text-label text-ink-3">Analyses</div>
              {found.pipelines.map(row)}
            </div>
          )}
          {found.runs.length > 0 && (
            <div role="group" aria-labelledby={`${listId}-runs`}>
              <div id={`${listId}-runs`} className="px-3 pt-3 pb-1 text-label text-ink-3">Runs</div>
              {found.runs.map(row)}
            </div>
          )}
          {found.tools.length > 0 && (
            <div role="group" aria-labelledby={`${listId}-tools`}>
              <div id={`${listId}-tools`} className="px-3 pt-3 pb-1 text-label text-ink-3">Tools</div>
              {found.tools.map(row)}
            </div>
          )}
          {found.types.length > 0 && (
            <div role="group" aria-labelledby={`${listId}-types`}>
              <div id={`${listId}-types`} className="px-3 pt-3 pb-1 text-label text-ink-3">Data types</div>
              {found.types.map(row)}
            </div>
          )}
        </div>
        {drafts.isError && <p className="m-0 px-5 pb-3 text-secondary text-ink-3">Pipelines could not be read</p>}
        {runs.isError && <p className="m-0 px-5 pb-3 text-secondary text-ink-3">Runs could not be read</p>}
        {!query && options.length === 0 && drafts.isSuccess && !runs.isPending && (
          <p className="m-0 px-5 py-4 text-secondary text-ink-3">No saved pipelines or runs yet</p>
        )}
        {query && options.length === 0 && !drafts.isPending && !runs.isPending && (
          <p className="m-0 px-5 pb-4 text-secondary text-ink-3">Nothing matches "{query}"</p>
        )}
        {typed && (
          <Link to={`/registry?${new URLSearchParams({ q: typed }).toString()}`} onClick={onClose}
                className="block px-5 py-3 border-t border-line text-secondary font-semibold text-now-ink no-underline hover:bg-surface-2">
            Search the Registry for "{typed}"
          </Link>
        )}
      </div>
    </div>
  );
}
