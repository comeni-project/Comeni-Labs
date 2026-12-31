import { useEffect, useState } from "react";
import { useLocation } from "react-router";

import { Refused } from "../api/client";
import { RailControls } from "../app/rail/RailContext";
import { Icon, isIconName } from "../app/rail/icons";
import { useTitle } from "../app/useTitle";
import { Empty, Failed, Loading } from "../ui/States";
import { drawnFor, TimelineAxis } from "./controls";
import { sourceOf } from "./shared";
import { SettingRow } from "./SettingRow";
import { type Entry, type Menu, type Server, useLastSweep, useMenu, useWienerMenu, useWrite } from "./usePreferences";

type Section = Menu["sections"][number];
type Page = Menu["pages"][number];

interface Group { section: Section; entries: Entry[] }
interface Place { id: string; label: string; intro: string; icon: string | null; tone: string; groups: Group[] }

/** Served sections under the page each names, in the pages' order (#696). The pages are the
 *  catalogue's: the browser keeps no copy of the structure. A section naming a page that is not
 *  served keeps its own title, after them, so a newly declared one still shows. */
export function placesOf(pages: Page[], sections: Section[]): Place[] {
  const places: Place[] = [...pages].sort((a, b) => a.order - b.order)
    .map((p) => ({ id: p.key, label: p.title, intro: p.lede, icon: p.icon, tone: p.tone, groups: [] }));
  for (const section of [...sections].sort((a, b) => a.order - b.order)) {
    const place = places.find((p) => p.id === section.page);
    const group = { section, entries: section.entries };
    if (place) place.groups.push(group);
    else places.push({ id: section.key, label: section.title, intro: section.lede ?? "", icon: null, tone: "ink", groups: [group] });
  }
  return places.filter((p) => p.groups.length > 0);
}

/** A page's icon tile, in its meaning family's colour. */
const TONES: Record<string, string> = {
  ai: "bg-ai-soft text-ai",
  done: "bg-done-soft text-done-ink",
  measured: "bg-measured-soft text-measured-ink",
  now: "bg-now-soft text-now-ink",
  regions: "bg-regions-soft text-regions",
  ink: "bg-surface-2 text-ink-2",
};

function PageIcon({ place, size }: { place: Place; size: number }) {
  if (!place.icon || !isIconName(place.icon)) return null;
  return (
    <span aria-hidden className={`inline-flex items-center justify-center shrink-0 rounded-control ${TONES[place.tone] ?? TONES.ink}`}
          style={{ width: size, height: size }}>
      <Icon name={place.icon} size={Math.round(size * 0.55)} />
    </span>
  );
}

const matches = (entry: Entry, query: string) =>
  `${entry.setting.label} ${entry.setting.description}`.toLowerCase().includes(query);

/** `/settings` · **Settings** (#693, board V3): summary tiles, search, then every page, listed in
 *  the side menu; `#<page>` opens at one. **Drawn from what the servers declare**: pages, sections
 *  and rows are served, and a change is written back to the server that serves it. */
export function SettingsPage() {
  useTitle("Settings");
  const menu = useMenu();
  const wiener = useWienerMenu();
  const write = useWrite();
  const { hash } = useLocation();
  const [refused, setRefused] = useState<{ key: string; message: string } | null>(null);
  const [query, setQuery] = useState("");
  const [saved, setSaved] = useState(0);
  const pages = menu.data?.pages ?? wiener.data?.pages ?? [];
  const sections = [...(menu.data?.sections ?? []), ...(wiener.data?.sections ?? [])];
  // Held until Mendel answers, so Wiener's sections never arrive first and jump the page.
  const places = menu.data ? placesOf(pages, sections) : [];
  const q = query.trim().toLowerCase();
  const shownPlaces = q
    ? places.map((p) => ({ ...p, groups: p.groups.map((g) => ({ ...g, entries: g.entries.filter((e) => matches(e, q)) }))
                                         .filter((g) => g.entries.length) })).filter((p) => p.groups.length)
    : places;
  useEffect(() => {
    if (hash && places.length) document.getElementById(hash.slice(1))?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }, [hash, places.length]);
  useEffect(() => {
    if (!saved) return;
    const timer = setTimeout(() => setSaved(0), 1800);
    return () => clearTimeout(timer);
  }, [saved]);

  const save = (key: string, value: unknown, served: Server, done?: () => void) => {
    setRefused(null);
    write.mutate({ key, value, served }, {
      onSuccess: () => { done?.(); setSaved(Date.now()); },
      onError: (error) => setRefused({ key, message: error instanceof Refused ? error.message : String(error) }),
    });
  };

  return (
    <div className="settings-scroll overflow-y-auto h-full">
      {places.length > 0 && (
        <RailControls label="Settings sections">
          <nav aria-label="Settings sections" className="flex flex-col gap-[2px]">
            {places.map((p) => (
              <a key={p.id} href={`#${p.id}`}
                 aria-current={hash === `#${p.id}` ? "location" : undefined}
                 className={`flex items-center gap-[10px] px-[8px] py-[5px] rounded-control text-[13px] no-underline
                             ${hash === `#${p.id}` ? "bg-hover text-ink font-semibold" : "text-ink-2 hover:bg-surface-2 hover:text-ink"}`}>
                <PageIcon place={p} size={22} />
                {p.label}
              </a>
            ))}
          </nav>
        </RailControls>
      )}
      <div className="settings-page">
        <header className="settings-header">
          <h1 className="m-0 text-[26px] font-semibold tracking-[-.02em]">Settings</h1>
        </header>
        {menu.isLoading && <Loading what="settings" />}
        {menu.error && <Failed error={menu.error} />}
        {menu.data && places.length === 0 && <Empty title="There are no settings to show." />}
        {places.length > 0 && <Tiles pages={pages} sections={sections} />}
        {places.length > 0 && (
          <label className="settings-search flex items-center gap-[10px] bg-surface border border-line rounded-panel px-[14px] h-[42px] text-ink-3
                            focus-within:border-now-line">
            <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden><circle cx="7" cy="7" r="4.5" fill="none" stroke="currentColor" strokeWidth="1.5" /><path d="M10.5 10.5L14 14" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
            <input type="search" aria-label="Search settings" placeholder="Search settings" value={query}
                   onChange={(e) => setQuery(e.target.value)}
                   className="flex-1 min-w-0 bg-transparent border-0 outline-none text-[14px] text-ink placeholder:text-ink-3" />
          </label>
        )}
        {wiener.error && (
          <p className="m-0 text-[13px] text-ink-3">
            Running could not be read: {wiener.error instanceof Error ? wiener.error.message : "no answer"}.
          </p>
        )}
        {q && shownPlaces.length === 0 && <p className="m-0 text-[14px] text-ink-2">No setting matches “{query.trim()}”.</p>}
        {shownPlaces.map((p) => (
          <section key={p.id} id={p.id} aria-labelledby={`${p.id}-title`} className="settings-section settle">
            <div className="flex items-start gap-[12px]">
              <PageIcon place={p} size={32} />
              <div className="flex flex-col gap-1">
                <h2 id={`${p.id}-title`} className="m-0 text-[19px] font-semibold">{p.label}</h2>
                {p.intro && <p className="m-0 text-[13.5px] text-ink-2">{p.intro}</p>}
              </div>
            </div>
            {p.groups.map((g) => (
              <div key={`${g.section.key}-${g.entries[0]?.setting.key}`} className="settings-group bg-surface border border-line rounded-panel">
                {p.groups.length > 1 && g.section.title !== p.label && (
                  <div className="pt-4 pb-1 flex flex-col gap-[2px]">
                    <h3 className="m-0 text-[14px] font-semibold text-ink">{g.section.title}</h3>
                    {g.section.lede && <p className="m-0 text-[12.5px] text-ink-3">{g.section.lede}</p>}
                  </div>
                )}
                {g.entries.some((e) => e.setting.control === "timeline") && <LastCleared served={g.section.served_by} />}
                {(() => {
                  const first = g.entries.find((e) => e.setting.control === "timeline");
                  return first ? <TimelineAxis entry={first} /> : null;
                })()}
                {blocksOf(g.entries).map((block) => {
                  const rows = block.entries.map((entry) => (
                    <SettingRow key={entry.setting.key} entry={entry} menu={menu.data}
                                onWrite={(value, done) => save(entry.setting.key, value, g.section.served_by, done)}
                                refusal={refused?.key === entry.setting.key ? refused.message : null} />
                  ));
                  return block.group
                    ? <Fold key={block.group} title={block.group} entries={block.entries} open={Boolean(q)}>{rows}</Fold>
                    : rows;
                })}
              </div>
            ))}
          </section>
        ))}
        <p className="m-0 text-[12.5px] text-ink-3">A value fixed when Comeni was set up always wins, and shows as locked.</p>
      </div>
      {saved > 0 && (
        <div role="status" aria-label="Saved" className="settings-saved settle">
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>
          Saved
        </div>
      )}
    </div>
  );
}

/** Consecutive rows that share a group, held together; rows with none stand alone (#698). */
function blocksOf(entries: Entry[]): { group: string | null; entries: Entry[] }[] {
  const blocks: { group: string | null; entries: Entry[] }[] = [];
  for (const entry of entries) {
    const group = entry.setting.group ?? null;
    const last = blocks[blocks.length - 1];
    if (group && last?.group === group) last.entries.push(entry);
    else blocks.push({ group, entries: [entry] });
  }
  return blocks;
}

/** A group of rows behind one disclosure (*Pick a model per task*), saying how many are changed,
 *  so a quiet group stays folded and a changed one says so before it is opened. A search opens it. */
function Fold({ title, entries, open, children }: { title: string; entries: Entry[]; open: boolean; children: React.ReactNode }) {
  const [shown, setShown] = useState(false);
  const changeable = entries.filter((e) => drawnFor(e).resettable);
  const changed = changeable.filter((e) => sourceOf(e) === "installation").length;
  const isOpen = shown || open;
  return (
    <div className="border-t border-line-soft first:border-t-0">
      <button type="button" aria-expanded={isOpen} onClick={() => setShown(!shown)}
              className="w-full flex items-center gap-[8px] py-[14px] border-0 bg-transparent text-left cursor-pointer text-[14px] text-ink">
        <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden className={`transition-transform duration-200 text-ink-3 ${isOpen ? "rotate-90" : ""}`}>
          <path d="M6 4l4 4-4 4" stroke="currentColor" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <span className="font-medium">{title}</span>
        <span className="text-[12.5px] text-ink-3">
          · {entries.length}{changeable.length ? (changed ? ` · ${changed} changed` : " · all as the default") : ""}
        </span>
      </button>
      {isOpen && <div className="settle pl-[21px]">{children}</div>}
    </div>
  );
}

/** The three tiles at the top (#696): each page that declares one sums itself up in its tile
 *  setting's value, worded by that setting's control. */
function Tiles({ pages, sections }: { pages: Page[]; sections: Section[] }) {
  const entries = new Map(sections.flatMap((s) => s.entries).map((e) => [e.setting.key, e]));
  const tiles = [...pages].sort((a, b) => a.order - b.order).filter((p) => p.tile && entries.has(p.tile));
  if (!tiles.length) return null;
  return (
    <div className="grid gap-[12px] [grid-template-columns:repeat(auto-fit,minmax(200px,1fr))]">
      {tiles.map((page) => {
        const entry = entries.get(page.tile!)!;
        return (
          <a key={page.key} href={`#${page.key}`}
             className="lift flex flex-col gap-[4px] bg-surface border border-line rounded-panel px-[16px] py-[14px] no-underline">
            <span className="text-[12px] text-ink-3">{page.tile_label}</span>
            <span className="text-[15px] font-semibold text-ink">{drawnFor(entry).summary(entry)}</span>
          </a>
        );
      })}
    </div>
  );
}

/** What each category is called when counted (Part H). Working files of either outcome are
 *  one thing to a reader: folders that went. */
const SWEPT: [string[], string, string][] = [
  [["work_succeeded", "work_failed"], "working folder", "working folders"],
  [["runs"], "run", "runs"],
  [["model_replies"], "reply", "replies"],
  [["drafts"], "draft", "drafts"],
];

/** *Last cleared 12 Oct: 3 working folders, 41 replies* — the line that says the limits above
 *  are being kept, read from the server that keeps them. */
function LastCleared({ served }: { served: Server }) {
  const last = useLastSweep(served, true);
  if (last.isPending || last.error) return null;
  const sweep = last.data;
  let words: string;
  if (!sweep) {
    words = "Not run yet.";
  } else {
    const day = new Date(sweep.ran_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
    const parts = SWEPT
      .map(([keys, one, many]) => {
        const n = keys.reduce((sum, k) => sum + (sweep.removed[k] ?? 0), 0);
        return n > 0 ? `${n} ${n === 1 ? one : many}` : null;
      })
      .filter(Boolean);
    words = `Last cleared ${day}: ${parts.length ? parts.join(", ") : "nothing was due"}.`;
  }
  return (
    <p data-testid="last-cleared" className="mt-[6px] mb-0 text-secondary text-ink-3">{words}</p>
  );
}
