import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation } from "react-router";

import { Ask } from "../../home/Ask";
import { OpenFile } from "../../home/OpenFile";
import { Icon } from "./icons";

/** **+ New analysis**, at the top of the rail on every page: a window with the ways to start one,
 *  as Home has them. Describe it in a sentence (with a model), add a folder of data (without), or
 *  open a pipeline file someone sent. Going anywhere closes it; so do Esc and a click outside. */
export function NewAnalysis({ mini }: { mini: boolean }) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);
  return (
    <>
      <button type="button" onClick={() => setOpen(true)} aria-label="New analysis" title="New analysis"
              aria-haspopup="dialog" aria-expanded={open}
              className={`flex items-center gap-2 rounded-button border border-now-line bg-now-soft text-now-ink
                          font-semibold text-[13px] cursor-pointer hover:brightness-[0.97] focus-visible:shadow-[var(--ring)]
                          ${mini ? "w-10 h-10 mx-auto justify-center mb-2" : "px-[10px] py-[8px] mb-3"}`}>
        <Icon name="plus" size={16} />{!mini && "New analysis"}
      </button>
      {open && <Start onClose={() => setOpen(false)} />}
    </>
  );
}

function Start({ onClose }: { onClose: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; }, [onClose]);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    input.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") close.current(); };
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("keydown", onKey); if (opener?.isConnected) opener.focus(); };
  }, []);
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-[14vh] px-4 bg-[var(--scrim)]"
         onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label="New analysis"
           className="w-full max-w-[680px] flex flex-col gap-4 p-5 rounded-panel border border-line bg-canvas shadow-e3">
        <div className="flex items-center justify-between">
          <h2 className="m-0 text-[17px] font-semibold text-ink">New analysis</h2>
          <button type="button" onClick={onClose} className="border-0 bg-transparent text-[12px] text-ink-3 cursor-pointer hover:text-ink">
            Esc to close
          </button>
        </div>
        <Ask starters={[]} inputRef={input} />
        <div className="flex items-center gap-2 text-[13px] text-ink-3">
          Someone sent you a pipeline?
          <OpenFile className="flex items-center gap-2 border-0 bg-transparent px-1 py-1 text-[13px] text-now-ink
                               cursor-pointer hover:underline" />
        </div>
      </div>
    </div>,
    document.body,
  );
}
