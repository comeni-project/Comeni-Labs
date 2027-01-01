import { useEffect, useRef, useState, type ReactNode } from "react";

import { Primary, Secondary } from "./blocks/parts";
import { useDownloadOptions, useDownloadResults, type FinishedRun } from "./useDownload";
import { bytes } from "../../format";
import { fitHeight, useFit, type Fit } from "../../ui/fit";

/** **Download** for a pipeline: a tick for each thing the zip may hold, and the results of a
 *  run beside it. The browser fetches each zip itself, so a large one never sits in this page. */
export function DownloadMenu({ draftId, onFile, startOpen = false, full = false }: {
  draftId: string; onFile: () => void;
  /** Fills its cell at the height of the buttons beside it, as in Home's preview. */
  full?: boolean;
  /** Opened at once: Home's row menu asks for *Download…* and the preview opens this. */
  startOpen?: boolean;
}) {
  const [open, setOpen] = useState(startOpen);
  const root = useRef<HTMLDivElement>(null);
  // Home's preview puts Download near the foot of the screen: there it opens upward.
  const fit = useFit(root, open, 480);
  const close = (refocus: boolean) => {
    setOpen(false);
    if (refocus) root.current?.querySelector<HTMLElement>("button")?.focus();
  };
  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  return (
    <div ref={root} className="relative whitespace-normal">
      <Secondary aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(!open)}
                 style={full ? { width: "100%", height: 38, paddingTop: 0, paddingBottom: 0, fontSize: 13 } : undefined}>
        Download
      </Secondary>
      {open && <DownloadPanel draftId={draftId} onFile={onFile} onClose={() => close(true)} fit={fit} />}
    </div>
  );
}

function DownloadPanel({ draftId, onFile, onClose, fit }: {
  draftId: string; onFile: () => void; onClose: () => void; fit: Fit;
}) {
  const { options, on, available, flip, loading, error } = useDownloadOptions(draftId);
  const results = useDownloadResults(draftId);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => { panel.current?.focus(); }, []);

  const base = `/api/pipeline/drafts/${encodeURIComponent(draftId)}`;
  const chosen = options.filter(on);
  const links = [
    ...(chosen.length ? [`${base}/download?${new URLSearchParams(chosen.map((o) => ["include", o.key]))}`] : []),
    ...(results.on ? [`/api/runs/${results.chosen!.run.id}/results.zip`] : []),
  ];
  const size = chosen.reduce((sum, o) => sum + o.bytes, results.on ? results.held!.bytes! : 0);
  const download = () => { links.forEach(save); onClose(); };

  return (
    <div ref={panel} role="dialog" aria-label="Download" tabIndex={-1} data-opens={fit.opens}
         onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); onClose(); } }}
         style={{ maxHeight: fitHeight(fit) }}
         className={`fixed inset-x-3 bottom-3 md:absolute md:inset-x-auto md:right-0 md:w-[420px] z-30 flex flex-col
                     rounded-panel border border-line bg-surface shadow-e3 text-ink outline-none
                     ${fit.opens === "up" ? "md:bottom-[calc(100%+6px)]" : "md:bottom-auto md:top-[calc(100%+6px)]"}`}>
      <div className="flex flex-col gap-[2px] p-2 overflow-y-auto">
        {loading && <p className="m-0 p-2 text-[13px] text-ink-3">Getting the pipeline ready…</p>}
        {error && <p role="alert" className="m-0 p-2 text-[13px] text-needs-you-ink">{error.message}</p>}
        {options.map((o) => (
          <Choice key={o.key} label={o.label} about={o.about} detail={sized(o.detail, o.bytes)} refused={o.refused}
                  notice={o.notice} on={on(o)} disabled={!available(o)} inset={!!o.requires} onFlip={() => flip(o)} />
        ))}
        {!loading && (
          <Choice label="Results from a run" about="What a finished run made, and its report, as a second zip"
                  detail={results.held?.total ? sized(files(results.held.total), results.held.bytes ?? 0) : ""}
                  refused={results.refused} on={results.on} disabled={!results.available} onFlip={results.flip}>
            {results.chosen && (
              <select aria-label="Which run" value={results.chosen.run.id} onChange={(e) => results.pick(e.target.value)}
                      className="mt-1 h-[32px] max-w-full px-2 rounded-control border border-line-2 bg-surface text-[12.5px] text-ink">
                {results.runs.map((r) => <option key={r.run.id} value={r.run.id}>{runWords(r)}</option>)}
              </select>
            )}
          </Choice>
        )}
      </div>
      <div className="flex items-center gap-3 px-4 py-3 border-t border-line">
        <div className="flex flex-col items-start gap-1 text-[12.5px]">
          {options.length > 0 && (
            <a href={`${base}/report`} target="_blank" rel="noopener" className="text-now-ink underline">Open the report</a>
          )}
          <button type="button" onClick={() => { onFile(); onClose(); }}
                  className="bg-transparent border-0 p-0 text-[12.5px] text-now-ink underline cursor-pointer">Just pipeline.yml</button>
        </div>
        <span className="ml-auto text-[12.5px] text-ink-3">{size > 0 && `About ${bytes(size)}`}</span>
        <Primary disabled={!links.length} onClick={download}>Download</Primary>
      </div>
    </div>
  );
}

function Choice({ label, about, detail, refused, notice, on, disabled, inset, onFlip, children }: {
  label: string; about: string; detail: string; refused?: string | null; notice?: string; on: boolean;
  disabled: boolean; inset?: boolean; onFlip: () => void; children?: ReactNode;
}) {
  return (
    <div className={`px-2 py-[7px] rounded-control ${inset ? "ml-6" : ""} ${disabled ? "" : "hover:bg-surface-2"}`}>
      <label className={`flex items-start gap-[10px] ${disabled ? "cursor-not-allowed" : "cursor-pointer"}`}>
        <input type="checkbox" aria-label={label} checked={on} disabled={disabled} onChange={onFlip}
               className="mt-[3px] w-[15px] h-[15px] shrink-0 accent-[var(--now)]" />
        <span className="min-w-0 flex flex-col">
          <span className={`text-[13.5px] font-semibold ${disabled ? "text-ink-3" : "text-ink"}`}>{label}</span>
          <span className="text-[12.5px] leading-[1.45] text-ink-3">{about}</span>
          {refused ? <span className="text-[12.5px] leading-[1.45] text-ink-3">{refused}</span>
            : detail && <span className="text-[12.5px] text-ink-2">{detail}</span>}
          {on && notice && <span className="mt-1 text-[12.5px] leading-[1.45] text-needs-you-ink">{notice}</span>}
        </span>
      </label>
      {children && <div className="pl-[25px]">{children}</div>}
    </div>
  );
}

const sized = (detail: string, size: number) => [detail, size > 0 && bytes(size)].filter(Boolean).join(" · ");
const files = (n: number) => `${n.toLocaleString("en")} file${n === 1 ? "" : "s"}`;

function runWords({ run, n, earlier, words }: FinishedRun): string {
  const day = new Date(run.submitted_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  return [`Run ${n}`, words, day, earlier && "earlier version"].filter(Boolean).join(" · ");
}

/** The browser's own download, as a click on a link is. */
function save(href: string) {
  const link = document.createElement("a");
  link.href = href;
  link.download = "";
  link.click();
}
