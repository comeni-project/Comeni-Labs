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
  const { callout, side } = placeCoach(box);
  return (
    <>
      {box ? (
        <div aria-hidden data-testid="guide-ring" className="guide-ring fixed z-40 pointer-events-none rounded-panel"
             style={{ top: box.top, left: box.left, width: box.width, height: box.height }} />
      ) : (
        <div aria-hidden className="fixed inset-0 z-40 pointer-events-none bg-[var(--scrim)]" />
      )}
      <div role="dialog" aria-label="Guide"
           className="fixed z-50 w-[380px] px-4 pt-4 pb-[14px] rounded-panel bg-coach text-coach-ink shadow-e3 flex flex-col gap-2"
           style={callout}>
        {side && <span aria-hidden data-side={side.side} className="coach-pointer" style={side.at} />}
        <span className="text-[15px] font-semibold">{guide.title}</span>
        <span className="text-[13px] leading-[1.55] text-coach-ink-2">{guide.body}</span>
        <span className="flex items-center gap-2 pt-1">
          {from && (
            <button type="button" onClick={() => navigate(from)}
                    className="h-[32px] px-3 rounded-control border border-coach-line bg-transparent text-[13px] font-semibold text-coach-ink cursor-pointer hover:bg-coach-hover">
              Back to where you were
            </button>
          )}
          <button type="button" onClick={close}
                  className="h-[32px] px-2 rounded-control border-0 bg-transparent text-[13px] text-coach-ink-3 cursor-pointer hover:text-coach-ink">
            Close
          </button>
        </span>
      </div>
    </>
  );
}

const WIDTH = 380;
const HEIGHT = 190;
const GAP = 16;

/** **Where the coach mark goes**: below its target when it fits, else above, else beside; its
 *  pointer on the side that faces the target. With no target, centred and without a pointer. */
function placeCoach(box: Box | null): { callout: { top: number; left: number };
                                         side: { side: "up" | "down" | "left" | "right"; at: { left?: number; top?: number } } | null } {
  const w = window.innerWidth, h = window.innerHeight;
  if (!box) return { callout: { top: h / 2 - HEIGHT / 2, left: w / 2 - WIDTH / 2 }, side: null };
  const centred = Math.max(16, Math.min(box.left + box.width / 2 - WIDTH / 2, w - WIDTH - 16));
  const pointX = Math.max(18, Math.min(box.left + box.width / 2 - centred - 7, WIDTH - 32));
  if (box.top + box.height + GAP + HEIGHT <= h - 16)
    return { callout: { top: box.top + box.height + GAP, left: centred }, side: { side: "up", at: { left: pointX } } };
  if (box.top - GAP - HEIGHT >= 16)
    return { callout: { top: box.top - GAP - HEIGHT, left: centred }, side: { side: "down", at: { left: pointX } } };
  const top = Math.max(16, Math.min(box.top + 20, h - HEIGHT - 16));
  const pointY = Math.max(18, Math.min(box.top + Math.min(box.height, 60) / 2 - top - 7, HEIGHT - 32));
  if (box.left + box.width + GAP + WIDTH <= w - 16)
    return { callout: { top, left: box.left + box.width + GAP }, side: { side: "left", at: { top: pointY } } };
  return { callout: { top, left: Math.max(16, box.left - GAP - WIDTH) }, side: { side: "right", at: { top: pointY } } };
}

/** **A link that opens a guide**, coming back to the page it is on. */
export function GuideLink({ guide, className, children }: { guide: GuideId; className?: string; children: ReactNode }) {
  const { pathname, search } = useLocation();
  return <Link to={guideAddress(guide, pathname + search)} className={className}>{children}</Link>;
}
