import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { GUIDES, guideAddress, type Guide, type GuideId } from "./guides";

type Box = { top: number; left: number; width: number; height: number };

/** **The guide on screen**, once, in the app shell: reads `?guide=`, finds its target, scrolls it
 *  into view, dims the page around it and rings it, and says what to do there. *Back* returns to the
 *  page that sent you (`?from=`); *Close* leaves you here. A target not on the page still gets the
 *  callout, centred, so the words are never lost. */
export function GuideLayer() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const location = useLocation();
  const id = params.get("guide");
  const guide: Guide | undefined = id ? (GUIDES as Record<string, Guide>)[id] : undefined;
  const [box, setBox] = useState<Box | null>(null);

  useEffect(() => {
    if (!guide) return;
    let first = true;
    const place = () => {
      const target = document.querySelector<HTMLElement>(`[data-guide="${CSS.escape(guide.target)}"]`);
      if (!target) { setBox(null); return; }
      if (first) { target.scrollIntoView?.({ block: "center" }); first = false; }
      const r = target.getBoundingClientRect();
      setBox({ top: r.top - 6, left: r.left - 6, width: r.width + 12, height: r.height + 12 });
    };
    place();
    // The target may draw after the page's data arrives, and moves as the page scrolls.
    const again = window.setInterval(place, 400);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => { window.clearInterval(again); window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [guide, location.pathname]);

  if (!guide) return null;
  const from = params.get("from");
  const close = () => {
    const next = new URLSearchParams(params);
    next.delete("guide"); next.delete("from");
    setParams(next, { replace: true });
  };
  const callout = box
    ? { top: box.top + box.height + 14, left: Math.max(16, Math.min(box.left + box.width - 380, window.innerWidth - 396)) }
    : { top: window.innerHeight / 2 - 90, left: window.innerWidth / 2 - 190 };
  return (
    <>
      {box ? (
        <div aria-hidden data-testid="guide-ring" className="guide-ring fixed z-40 pointer-events-none rounded-panel"
             style={{ top: box.top, left: box.left, width: box.width, height: box.height }} />
      ) : (
        <div aria-hidden className="fixed inset-0 z-40 pointer-events-none bg-[var(--scrim)]" />
      )}
      <div role="dialog" aria-label="Guide" className="fixed z-50 w-[380px] p-4 rounded-panel bg-surface shadow-e2 flex flex-col gap-2"
           style={callout}>
        <span className="text-[13.5px] font-semibold text-ink">{guide.title}</span>
        <span className="text-[13px] leading-[1.5] text-ink-2">{guide.body}</span>
        <span className="flex gap-2 pt-1">
          {from && (
            <button type="button" onClick={() => navigate(from)}
                    className="h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[13px] font-semibold text-ink cursor-pointer hover:bg-surface-2">
              Back to where you were
            </button>
          )}
          <button type="button" onClick={close}
                  className="h-[32px] px-3 rounded-control border-0 bg-transparent text-[13px] text-ink-3 cursor-pointer hover:text-ink">
            Close
          </button>
        </span>
      </div>
    </>
  );
}

/** **A link that opens a guide**, coming back to the page it is on. */
export function GuideLink({ guide, className, children }: { guide: GuideId; className?: string; children: ReactNode }) {
  const { pathname, search } = useLocation();
  return <Link to={guideAddress(guide, pathname + search)} className={className}>{children}</Link>;
}
