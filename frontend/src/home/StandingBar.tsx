import { useState, type ReactNode } from "react";

import type { Parts } from "./progress";

const ORDER: [keyof Parts, string][] = [
  ["done", "bg-done"], ["now", "bg-now-mid"], ["ask", "bg-measured"], ["failed", "bg-needs-you"], ["todo", "bg-line"],
];

/** **One bar for where an analysis stands**: its steps done, running, waiting on the person,
 *  failed and to come, side by side in proportion. Dashed and empty when there are no steps. */
export function StandingBar({ parts, words, detail }: {
  parts: Parts; words: string;
  /** More on hover: the run's progress, or its place's queue (board row 10). */
  detail?: ReactNode;
}) {
  const [shown, setShown] = useState(false);
  const total = ORDER.reduce((n, [k]) => n + parts[k], 0);
  const bar = !total
    ? <div role="img" aria-label={words} className="h-[6px] rounded-full border border-dashed border-line-2" />
    : (
      <div role="img" aria-label={words} className="flex h-[6px] gap-[2px] rounded-full overflow-hidden">
        {ORDER.filter(([k]) => parts[k] > 0).map(([k, colour]) => (
          <span key={k} className={colour} style={{ flexGrow: parts[k] }} />
        ))}
      </div>
    );
  if (!detail) return bar;
  return (
    <div className="relative py-[6px] -my-[6px]" onMouseEnter={() => setShown(true)} onMouseLeave={() => setShown(false)}>
      {bar}
      {shown && (
        <div role="tooltip" className="absolute left-0 top-[18px] z-30 w-[300px] p-3 rounded-panel border border-line bg-surface shadow-e2 flex flex-col gap-2 text-[12.5px] pointer-events-none">
          {detail}
        </div>
      )}
    </div>
  );
}

/** A run's progress on hover: its steps done, running and to come, and the step it is on. */
export function ProgressDetail({ parts, words }: { parts: Parts; words: string }) {
  const figure = (n: number, label: string) => <span><b className="text-[14px] tabular-nums">{n}</b> {label}</span>;
  return (
    <>
      <span className="grid grid-cols-3 gap-2 text-ink-2">
        {figure(parts.done, "done")}{figure(parts.now, "running")}{figure(parts.todo + parts.ask, "to come")}
      </span>
      <span className="text-ink">{words}</span>
    </>
  );
}

/** A queued run's place in its place's queue, on hover: the queue in order, this one marked. */
export function QueueDetail({ place, names }: { place: string; names: { name: string; current: boolean }[] }) {
  return (
    <>
      <span className="text-ink-3">{place} queue</span>
      <ol className="list-none m-0 p-0 flex flex-col gap-[2px]">
        {names.map((n, i) => (
          <li key={i} data-current={n.current || undefined}
              className={`flex gap-2 px-2 py-[5px] rounded-control ${n.current ? "bg-now-soft font-semibold text-ink" : "text-ink-2"}`}>
            <span className="font-data text-ink-3 w-4">{i + 1}.</span><span className="truncate">{n.name}</span>
          </li>
        ))}
      </ol>
    </>
  );
}
