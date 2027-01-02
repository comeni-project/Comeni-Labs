import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useLocation, useNavigate, useSearchParams } from "react-router";

import { analysisAddress } from "../app/address";
import { Icon, type IconName } from "../app/rail/icons";
import { useAiConfigured } from "./useAiConfigured";
import { useBegin } from "./useBegin";
import { useDropZone } from "./drop";
import { OpenFile, useOpenPipeline } from "./OpenFile";
import { useStart } from "./useStart";
import { useStartFromData } from "./useStartFromData";
import { GuideLink } from "../ui/GuideLayer";

/** **New analysis** where analyses are: in the header of Home's list, and as a + beside the
 *  analysis switcher once one is open. Both open the same window with the three ways to start. */
export function NewAnalysis({ look }: { look: "header" | "plus" }) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const [params, setParams] = useSearchParams();
  useEffect(() => setOpen(false), [pathname]);
  // `?new=1` opens it (the setup card's *Start your own analysis*), once: the parameter is dropped.
  useEffect(() => {
    if (look !== "header" || params.get("new") !== "1") return;
    setOpen(true);
    const next = new URLSearchParams(params);
    next.delete("new");
    setParams(next, { replace: true });
  }, [look, params, setParams]);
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

/** The three ways, side by side: say what you want to find out (with a model), start from your data
 *  (a button, or a dropped folder or files), or open a pipeline file (a button, or a drop). */
function Ways({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const model = useAiConfigured();
  const [prompt, setPrompt] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  // The analysis opens on Data: the files come first, then the pipeline (as Home's bar does).
  const begin = useBegin((started) => navigate(analysisAddress(started.session.draft_id, "data")));
  const folder = useStart("data");
  const data = useStartFromData();
  const pipeline = useOpenPipeline();
  const dataZone = useDropZone((drop) => { pipeline.clear(); void data.take(drop); });
  const pipelineZone = useDropZone((drop) => { data.clear(); pipeline.take(drop); });
  // Files dragged anywhere over the window: both places that take them show where to let go.
  const [carrying, setCarrying] = useState(0);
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
  const files = (e: React.DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes("Files");

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4 bg-[var(--scrim)] overflow-y-auto"
         onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label="New analysis" data-guide="home.new-analysis"
           onDragEnter={(e) => { if (files(e)) setCarrying((n) => n + 1); }}
           onDragLeave={() => setCarrying((n) => Math.max(0, n - 1))}
           onDrop={() => setCarrying(0)}
           onDragOver={(e) => { if (files(e)) e.preventDefault(); }}
           className="w-full max-w-[920px] flex flex-col gap-5 p-6 mb-8 rounded-panel border border-line bg-canvas shadow-e3">
        <div className="flex items-center justify-between">
          <h2 className="m-0 text-[17px] font-semibold text-ink">New analysis</h2>
          <button type="button" onClick={onClose}
                  className="border-0 bg-transparent text-[12px] text-ink-3 cursor-pointer hover:text-ink">Esc to close</button>
        </div>
        <div className={`grid gap-4 ${model.configured ? "md:grid-cols-[1.4fr_1fr_1fr]" : "md:grid-cols-3"}`}>
          {!model.pending && !model.configured ? (
            <Way icon="spark" title="Describe it" about="Needs a model to read your words.">
              <GuideLink guide="set-up-a-model" className={OUTLINED}>Set up a model</GuideLink>
            </Way>
          ) : (
            <Way icon="spark" title="Describe it" about="Say what you want to find out.">
              <form aria-label="describe a new analysis" className="flex flex-col gap-2"
                    onSubmit={(e) => { e.preventDefault(); if (ready) begin.mutate({ prompt: prompt.trim() }); }}>
                <textarea ref={input} value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3}
                          aria-label="What do you want to find out?" disabled={begin.isPending}
                          placeholder="Which genes change in treated samples?"
                          className="resize-none px-3 py-2 rounded-control border border-line bg-surface text-[13px] text-ink
                                     outline-none focus:shadow-[var(--ring)]" />
                <button type="submit" disabled={!ready}
                        className="self-start h-[33px] px-4 border-0 rounded-button font-semibold text-[13px] cursor-pointer
                                   bg-action text-on-action shadow-raise disabled:cursor-not-allowed disabled:opacity-40">
                  {begin.isPending ? "Starting…" : "Start"}
                </button>
              </form>
            </Way>
          )}
          <Way icon="data" title="Start from your data" about="Drop a folder or files, or pick them."
               zone={dataZone} carrying={carrying > 0} lets="Drop to find it in your data folders"
               busy={data.now.state === "looking" ? "Looking in your data folders…" : undefined}
               problem={data.now.state === "refused" ? data.now.why : null}>
            {data.now.state === "choose" ? (
              <div className="flex flex-col gap-2">
                <p className="m-0 text-[12.5px] text-ink-2">Two folders are called {data.now.item}. Which one?</p>
                {data.now.folders.map((f) => (
                  <button key={f} type="button" onClick={() => data.choose(f)}
                          className="text-left px-3 py-2 rounded-control border border-line-2 bg-surface text-[12.5px] text-ink
                                     font-mono truncate cursor-pointer hover:bg-hover">{f}</button>
                ))}
              </div>
            ) : (
              <button type="button" onClick={() => folder.mutate()} disabled={folder.isPending} className={OUTLINED}>
                {folder.isPending ? "Starting…" : "Add a folder or files"}
              </button>
            )}
          </Way>
          <Way icon="registry" title="Open a pipeline file" about="Drop or choose a pipeline.yml."
               zone={pipelineZone} carrying={carrying > 0} lets="Drop to open this pipeline"
               busy={pipeline.pending ? "Opening…" : undefined} problem={pipeline.error}>
            <OpenFile label="Choose a file" className={OUTLINED} opener={pipeline} quiet />
          </Way>
        </div>
        {error && <p role="alert" className="m-0 text-[12.5px] text-needs-you-ink">{error.message}</p>}
      </div>
    </div>,
    document.body,
  );
}

/** The outlined button each way ends with, so the three sit on one line. */
const OUTLINED = "self-start flex items-center gap-2 h-[36px] px-4 rounded-button border border-line-2 bg-surface text-[13px] font-semibold text-ink no-underline cursor-pointer hover:bg-hover";

/** One way to start. With a `zone` it takes a drop: while files are carried over the window it shows
 *  a dashed edge, and under the pointer the edge marches and an arrow says what letting go does. */
function Way({ icon, title, about, children, zone, carrying = false, lets, busy, problem }: {
  icon: IconName; title: string; about: string; children: ReactNode;
  zone?: ReturnType<typeof useDropZone>; carrying?: boolean; lets?: string; busy?: string; problem?: string | null;
}) {
  const over = !!zone?.over;
  return (
    <section aria-label={title} {...zone?.zone}
             className={`relative flex flex-col gap-4 p-5 rounded-panel border bg-surface transition-colors
                         ${problem ? "border-needs-you-line" : over ? "border-transparent bg-now-soft" : "border-line"}`}>
      {over && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 rounded-panel bg-now-soft text-now-ink pointer-events-none">
          <span className="drop-nod"><Icon name="down" size={22} /></span>
          <span className="text-[13px] font-semibold">{lets}</span>
        </div>
      )}
      {zone && (carrying || over) && (
        <svg aria-hidden className={`absolute inset-0 w-full h-full pointer-events-none ${over ? "drop-ants" : ""}`}>
          <rect x="1" y="1" rx="11" fill="none" style={{ width: "calc(100% - 2px)", height: "calc(100% - 2px)" }}
                stroke={over ? "var(--now)" : "var(--line-2)"} strokeWidth={over ? 2 : 1.5}
                strokeDasharray={over ? undefined : "7 5"} />
        </svg>
      )}
      <span className="w-[32px] h-[32px] rounded-control flex items-center justify-center bg-now-soft text-now-ink"><Icon name={icon} size={16} /></span>
      <div className="flex flex-col gap-[6px]">
        <h3 className="m-0 text-[14px] font-semibold text-ink">{title}</h3>
        <p className="m-0 text-[12.5px] leading-[1.45] text-ink-2">{about}</p>
      </div>
      {problem && <p role="alert" className="m-0 text-[12.5px] leading-[1.45] text-needs-you-ink">{problem}</p>}
      <div className="mt-auto pt-1 flex flex-col gap-2">
        {busy ? <p role="status" className="m-0 h-[36px] flex items-center text-[12.5px] text-ink-2">{busy}</p> : children}
      </div>
    </section>
  );
}
