import { useState } from "react";
import { Link, useLocation } from "react-router";

import { guideAddress } from "../ui/guides";
import { useOnboarding } from "./useOnboarding";

const RING = 2 * Math.PI * 13;

/** **The setup card** (onboarding spec, board *Home: setup card*): what has to be true before
 *  Comeni is useful, each line ticked by the server's facts. One line opens at a time, with Show me
 *  and what ticks it. It leaves by itself once every line is done; Hide keeps it away (Settings ›
 *  This install brings it back). Nothing shows until the facts arrive. */
export function SetupCard() {
  const { ready, shown, steps, count, hide, error } = useOnboarding();
  const [open, setOpen] = useState<string | null>(null);
  const { pathname, search } = useLocation();
  if (!ready || !shown || count.done === count.all) return null;
  const here = pathname + search;
  return (
    <section aria-label="Set up Comeni" className="rounded-panel border border-now-line bg-surface overflow-hidden">
      <div className="h-[70px] px-4 flex items-center gap-3 bg-now-soft">
        <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden>
          <circle cx="17" cy="17" r="13" fill="none" stroke="var(--now-line)" strokeWidth="4" />
          <circle cx="17" cy="17" r="13" fill="none" stroke="var(--now)" strokeWidth="4" strokeLinecap="round"
                  strokeDasharray={`${(RING * count.done) / count.all} ${RING}`} transform="rotate(-90 17 17)" />
        </svg>
        <span className="flex flex-col gap-[1px]">
          <span className="text-[14.5px] font-semibold text-ink">Set up Comeni</span>
          <span className="text-[12.5px] text-now-ink">{count.done} of {count.all} done</span>
        </span>
        <button type="button" onClick={hide}
                className="ml-auto border-0 bg-transparent p-[6px] text-[12.5px] text-now-ink cursor-pointer hover:underline">
          Hide
        </button>
      </div>
      {error && <p role="alert" className="m-0 px-4 py-2 text-[12.5px] text-needs-you-ink">The card could not be hidden: {error.message}</p>}
      <ol className="m-0 p-0 list-none">
        {steps.map((step, i) => {
          const isOpen = open === step.id;
          const to = "guide" in step.show ? guideAddress(step.show.guide, here) : step.show.to;
          const first = step.forMaintainers && !steps[i - 1]?.forMaintainers;
          return (
            <li key={step.id} className={`border-t border-line-soft ${isOpen ? "bg-surface-2" : ""}`}>
              {first && (
                <span className="block px-4 pt-[10px] pb-[2px] text-[11.5px] font-semibold tracking-[.04em] uppercase text-ink-3">For maintainers</span>
              )}
              <button type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : step.id)}
                      className="w-full h-[43px] px-4 flex items-center gap-[10px] border-0 bg-transparent text-left cursor-pointer hover:bg-surface-2">
                {step.isDone ? (
                  <span data-done aria-label="done" className="w-5 h-5 shrink-0 rounded-full bg-now flex items-center justify-center">
                    <svg width="10" height="10" viewBox="0 0 10 10" aria-hidden>
                      <path d="M2 5.2 L4.2 7.3 L8 2.8" fill="none" stroke="var(--surface)" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                  </span>
                ) : (
                  <span className="w-5 h-5 shrink-0 rounded-full border-[1.5px] border-line-2 flex items-center justify-center text-[11px] font-semibold text-ink-2">
                    {i + 1}
                  </span>
                )}
                <span className={`text-[13.5px] ${step.isDone ? "text-ink-3" : "text-ink"}`}>{step.title}</span>
                {step.optional && <span className="text-[12px] text-ink-3">optional</span>}
                <span aria-hidden className="ml-auto text-[10px] text-ink-3">▾</span>
              </button>
              {isOpen && (
                <div className="pl-[46px] pr-4 pb-[14px] flex flex-col gap-2">
                  <span className="text-[12.5px] leading-[1.5] text-ink-2">{step.body}</span>
                  <span className="flex items-center gap-[10px]">
                    <Link to={to} className="shrink-0 whitespace-nowrap h-[32px] px-3 inline-flex items-center rounded-control bg-action text-on-action shadow-raise text-[13px] font-semibold no-underline">
                      Show me
                    </Link>
                    <span className="text-[12px] text-ink-3">{step.done}</span>
                  </span>
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
