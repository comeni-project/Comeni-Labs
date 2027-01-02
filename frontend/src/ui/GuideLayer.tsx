import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { useOnboardingAnswer } from "../onboarding/useOnboarding";
import { useWrite } from "../preferences/usePreferences";
import { GUIDES, guideAddress, type Guide, type GuideId } from "./guides";
import { TOURS, tourAddress, useTourContext, type TourContext } from "./tours";

type Box = { top: number; left: number; width: number; height: number };

/** **Guidance on screen**, once, in the app shell: a guide (`?guide=`) or a tour stop
 *  (`?tour=&stop=`), each drawn as the same coach mark: the page dimmed around a ringed target,
 *  and a dark card pointing at it. A target not on the page still gets the card, centred, so the
 *  words are never lost. */
export function GuideLayer() {
  const [params] = useSearchParams();
  if (params.get("tour")) return <TourStop />;
  return <GuideStop />;
}

/** One guide: *Back to where you were* returns to the page that sent you (`?from=`); *Close*
 *  leaves you here. */
function GuideStop() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const id = params.get("guide");
  const guide: Guide | undefined = id ? (GUIDES as Record<string, Guide>)[id] : undefined;
  const box = useTargetBox(guide?.target ?? null);
  if (!guide) return null;
  const from = params.get("from");
  const close = () => {
    const next = new URLSearchParams(params);
    next.delete("guide"); next.delete("from");
    setParams(next, { replace: true });
  };
  return (
    <CoachMark box={box} label="Guide" title={guide.title} body={guide.body}>
      {from && <button type="button" onClick={() => navigate(from)} className={BACK}>Back to where you were</button>}
      <button type="button" onClick={close} className={QUIET}>Close</button>
    </CoachMark>
  );
}

/** One stop of a tour. The tour's place is the address, so Back, Next and a reload all work; a
 *  stop whose page cannot be filled (no example run yet) is left out of the count and skipped.
 *  Leaving the stop's page by hand ends the tour without marking it finished. */
function TourStop() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const answer = useOnboardingAnswer();
  const write = useWrite();
  const { ready, ...found } = useTourContext();
  const [extra, setExtra] = useState<TourContext>({});
  const [opening, setOpening] = useState<string | null>(null);
  const context: TourContext = { ...found, ...extra };
  const id = params.get("tour") ?? "";
  const n = Number(params.get("stop"));
  const tour = TOURS[id];
  const stop = tour?.stops[n - 1];
  // A stop is counted when its page can be filled, or when a stop from here on opens the example
  // first and the example is all that stop lacks (opening it never makes a run).
  const opens = (k: number) => tour.stops.some((st, j) => j + 1 >= n && j + 1 < k && st.next?.run)
    && tourAddress(id, k, { ...context, example: context.example ?? "example" }) !== null;
  const reachable = tour ? tour.stops.map((_, i) => i + 1)
    .filter((i) => i === n || tourAddress(id, i, context) || opens(i)) : [];
  const after = reachable.filter((i) => i > n);
  const before = reachable.filter((i) => i < n);
  const last = after.length === 0;
  const box = useTargetBox(stop?.target ?? null);
  const actBox = useTargetBox(stop?.act?.target ?? null);

  const go = (to: number, ctx: TourContext = context) => {
    const address = tourAddress(id, to, ctx);
    if (address) navigate(address);
  };
  const next = async (given: TourContext = {}) => {
    let more: TourContext = given;
    try {
      if (stop?.next?.run) more = { ...more, ...(await stop.next.run()) };
    } catch (failed) {
      setOpening(`That did not work: ${failed instanceof Error ? failed.message : String(failed)}`);
      return;
    }
    setOpening(null);
    setExtra((e) => ({ ...e, ...more }));
    const ctx = { ...context, ...more };
    const to = tour.stops.map((_, i) => i + 1).find((i) => i > n && tourAddress(id, i, ctx));
    if (to) go(to, ctx);
    else finish();
  };
  const finish = () => {
    const done = answer.data?.tours_finished ?? [];
    const value = (done.includes(id) ? done : [...done, id]).join(",");
    write.mutate({ key: "system.tours_finished", value }, { onSuccess: () => navigate("/") });
  };
  const skip = () => {
    const rest = new URLSearchParams(params);
    rest.delete("tour"); rest.delete("stop");
    setParams(rest, { replace: true });
  };

  // A stop that waits for a click moves on when its own target is clicked.
  useEffect(() => {
    if (!stop?.act || last) return;
    const target = document.querySelector<HTMLElement>(`[data-guide="${CSS.escape(stop.act.target)}"]`);
    if (!target) return;
    const moveOn = () => { void next(); };
    target.addEventListener("click", moveOn);
    return () => target.removeEventListener("click", moveOn);
  });

  if (!tour || !stop || !ready) return null;
  const here = tourAddress(id, n, context);
  if (here && here.split("?")[0] !== pathname) return null;
  if (!here && stop.page.split("?")[0] !== pathname) return null;
  const position = reachable.indexOf(n) + 1;
  const Wrap = stop.wrap;
  const onward = last
    ? <button type="button" onClick={finish} className={NEXT}>Finish</button>
    : <button type="button" onClick={() => void next()} className={NEXT}>{stop.next?.label ?? "Next"}</button>;
  return (
    <>
      {actBox && !last && (
        <span aria-hidden data-testid="tour-beacon" className="tour-beacon fixed z-[60] pointer-events-none"
              style={{ top: actBox.top + 4, left: actBox.left + actBox.width - 18 }} />
      )}
      <CoachMark box={box} label={stop.title} title={stop.title} body={stop.body}
                 top={<Progress at={position} of={reachable.length} />}
                 tryIt={last ? undefined : stop.tryIt}
                 problem={write.error ? `The tour could not be marked finished: ${write.error.message}` : opening ?? undefined}>
        {(!last || Wrap) && <button type="button" onClick={skip} className={QUIET}>Skip tour</button>}
        <span className="flex-1" />
        {before.length > 0 && (
          <button type="button" onClick={() => go(before[before.length - 1])} className={BACK}>Back</button>
        )}
        {Wrap ? <Wrap context={context} next={(more) => void next(more)}>{onward}</Wrap> : onward}
      </CoachMark>
    </>
  );
}

function Progress({ at, of }: { at: number; of: number }) {
  return (
    <span className="flex items-center gap-[3px]">
      {Array.from({ length: of }, (_, i) => (
        <span key={i} className={`w-[18px] h-[3px] rounded-full ${i < at ? "bg-coach-accent" : "bg-coach-line"}`} />
      ))}
      <span className="ml-2 text-[12px] text-coach-ink-3">{at} of {of}</span>
    </span>
  );
}

const BTN = "h-[32px] px-3 rounded-control text-[13px] font-semibold cursor-pointer whitespace-nowrap";
const BACK = `${BTN} border border-coach-line bg-transparent text-coach-ink hover:bg-coach-hover`;
const NEXT = `${BTN} border border-coach-accent bg-coach-accent text-coach`;
const QUIET = "h-[32px] px-1 rounded-control border-0 bg-transparent text-[13px] text-coach-ink-3 cursor-pointer hover:text-coach-ink";

/** **The coach mark**: the ring (or the whole page dimmed, with no target) and the dark card with
 *  its pointer facing the target. */
function CoachMark({ box, label, title, body, top, tryIt, problem, children }: {
  box: Box | null; label: string; title: string; body: string; top?: ReactNode; tryIt?: string;
  problem?: string; children: ReactNode;
}) {
  const { callout, side } = placeCoach(box);
  return (
    <>
      {box ? (
        <div aria-hidden data-testid="guide-ring" className="guide-ring fixed z-40 pointer-events-none rounded-panel"
             style={{ top: box.top, left: box.left, width: box.width, height: box.height }} />
      ) : (
        <div aria-hidden className="fixed inset-0 z-40 pointer-events-none bg-[var(--scrim)]" />
      )}
      <div role="dialog" aria-label={label}
           className="fixed z-[60] w-[380px] px-4 pt-4 pb-[14px] rounded-panel bg-coach text-coach-ink shadow-e3 flex flex-col gap-2"
           style={callout}>
        {side && <span aria-hidden data-side={side.side} className="coach-pointer" style={side.at} />}
        {top}
        <span className="text-[15px] font-semibold">{title}</span>
        <span className="text-[13px] leading-[1.55] text-coach-ink-2">{body}</span>
        {tryIt && <span className="text-[13px] text-coach-accent">{tryIt}</span>}
        {problem && <span role="alert" className="text-[12.5px] text-coach-accent">{problem}</span>}
        <span className="flex items-center gap-2 pt-1">{children}</span>
      </div>
    </>
  );
}

/** **Where a `data-guide` target is**, followed as the page draws and scrolls; `null` when it is
 *  not on the page. Scrolled into view once. */
function useTargetBox(target: string | null): Box | null {
  const location = useLocation();
  const [box, setBox] = useState<Box | null>(null);
  useEffect(() => {
    if (!target) { setBox(null); return; }
    let first = true;
    const place = () => {
      const found = document.querySelector<HTMLElement>(`[data-guide="${CSS.escape(target)}"]`);
      if (!found) { setBox(null); return; }
      if (first) { found.scrollIntoView?.({ block: "center" }); first = false; }
      const r = found.getBoundingClientRect();
      setBox({ top: r.top - 6, left: r.left - 6, width: r.width + 12, height: r.height + 12 });
    };
    place();
    // The target may draw after the page's data arrives, and moves as the page scrolls.
    const again = window.setInterval(place, 400);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => { window.clearInterval(again); window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [target, location.pathname]);
  return box;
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
