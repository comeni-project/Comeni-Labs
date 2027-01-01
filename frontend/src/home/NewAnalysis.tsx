import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link, useLocation, useNavigate } from "react-router";

import { analysisAddress } from "../app/address";
import { Icon, type IconName } from "../app/rail/icons";
import { OpenFile } from "./OpenFile";
import { useAiConfigured } from "./useAiConfigured";
import { useBegin } from "./useBegin";
import { useStart } from "./useStart";

/** **New analysis** where analyses are: in the header of Home's list, and as a + beside the
 *  analysis switcher once one is open. Both open the same window with the three ways to start. */
export function NewAnalysis({ look }: { look: "header" | "plus" }) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} aria-haspopup="dialog" aria-expanded={open}
              aria-label="New analysis" title="New analysis"
              className={look === "header"
                ? `self-start flex items-center gap-[5px] whitespace-nowrap h-[31px] pl-[11px] pr-[14px] rounded-button border-0 bg-action
                   text-on-action shadow-raise text-[13px] font-semibold cursor-pointer focus-visible:shadow-[var(--ring)]`
                : `w-[38px] shrink-0 flex items-center justify-center rounded-control border border-line bg-surface
                   text-ink-2 cursor-pointer hover:bg-surface-2 hover:text-ink focus-visible:shadow-[var(--ring)]`}>
        <Icon name="plus" size={15} />{look === "header" && "New analysis"}
      </button>
      {open && <Ways onClose={() => setOpen(false)} />}
    </>
  );
}

/** The three ways, side by side: say what you want to find out (with a model), start from a
 *  folder of data (no model needed), or open a pipeline file someone sent. */
function Ways({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const model = useAiConfigured();
  const [prompt, setPrompt] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  // The analysis opens on Data: the files come first, then the pipeline (as Home's bar does).
  const begin = useBegin((started) => navigate(analysisAddress(started.session.draft_id, "data")));
  const folder = useStart("data");
  const ready = model.configured && prompt.trim().length > 0 && !begin.isPending;
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; }, [onClose]);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    input.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close.current(); };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); if (opener?.isConnected) opener.focus(); };
  }, []);
  const error = begin.error ?? folder.error;

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4 bg-[var(--scrim)] overflow-y-auto"
         onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label="New analysis"
           className="w-full max-w-[880px] flex flex-col gap-4 p-5 mb-8 rounded-panel border border-line bg-canvas shadow-e3">
        <div className="flex items-center justify-between">
          <h2 className="m-0 text-[17px] font-semibold text-ink">New analysis</h2>
          <button type="button" onClick={onClose}
                  className="border-0 bg-transparent text-[12px] text-ink-3 cursor-pointer hover:text-ink">Esc to close</button>
        </div>
        <div className="grid gap-3 md:grid-cols-[1.4fr_1fr_1fr]">
          <Way icon="spark" title="Describe it" about="Say what you want to find out. The AI suggests the steps, and you check each one.">
            <form aria-label="describe a new analysis" className="flex flex-col gap-2"
                  onSubmit={(e) => { e.preventDefault(); if (ready) begin.mutate({ prompt: prompt.trim() }); }}>
              <textarea ref={input} value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3}
                        aria-label="What do you want to find out?" disabled={!model.configured || begin.isPending}
                        placeholder={model.configured ? "Which genes change in treated samples?" : "Needs a model"}
                        className="resize-none px-3 py-2 rounded-control border border-line bg-surface text-[13px] text-ink
                                   outline-none focus:shadow-[var(--ring)] disabled:opacity-60" />
              {!model.pending && !model.configured ? (
                <Link to="/settings#models" className="text-[12.5px] text-now-ink">Set up a model first</Link>
              ) : (
                <button type="submit" disabled={!ready}
                        className="self-start px-4 py-[7px] border-0 rounded-button font-semibold text-[13px] cursor-pointer
                                   bg-action text-on-action shadow-raise disabled:cursor-not-allowed disabled:opacity-40">
                  {begin.isPending ? "Starting…" : "Start"}
                </button>
              )}
            </form>
          </Way>
          <Way icon="data" title="Start from a folder" about="Pick the folder your files are in. You choose the steps. No model needed.">
            <button type="button" onClick={() => folder.mutate()} disabled={folder.isPending}
                    className="self-start px-4 py-[7px] rounded-button border border-line-2 bg-surface text-[13px] text-ink
                               cursor-pointer hover:bg-hover">
              {folder.isPending ? "Starting…" : "Add a folder"}
            </button>
          </Way>
          <Way icon="registry" title="Open a pipeline file" about="Someone sent you a pipeline.yml. Open it to run it or change it.">
            <OpenFile label="Choose a file"
                      className="self-start flex items-center gap-2 px-4 py-[7px] rounded-button border border-line-2 bg-surface
                                 text-[13px] text-ink cursor-pointer hover:bg-hover" />
          </Way>
        </div>
        {error && <p role="alert" className="m-0 text-[12.5px] text-needs-you-ink">{error.message}</p>}
      </div>
    </div>,
    document.body,
  );
}

function Way({ icon, title, about, children }: { icon: IconName; title: string; about: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3 p-4 rounded-panel border border-line bg-surface">
      <span className="w-[32px] h-[32px] rounded-control flex items-center justify-center bg-now-soft text-now-ink"><Icon name={icon} size={16} /></span>
      <div className="flex flex-col gap-1">
        <h3 className="m-0 text-[14px] font-semibold text-ink">{title}</h3>
        <p className="m-0 text-[12.5px] leading-[1.45] text-ink-2">{about}</p>
      </div>
      <div className="mt-auto flex flex-col">{children}</div>
    </section>
  );
}
