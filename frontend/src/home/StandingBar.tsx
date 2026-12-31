import type { Parts } from "./progress";

const ORDER: [keyof Parts, string][] = [
  ["done", "bg-done"], ["now", "bg-now-mid"], ["ask", "bg-measured"], ["failed", "bg-needs-you"], ["todo", "bg-line"],
];

/** **One bar for where an analysis stands**: its steps done, running, waiting on the person,
 *  failed and to come, side by side in proportion. Dashed and empty when there are no steps. */
export function StandingBar({ parts, words }: { parts: Parts; words: string }) {
  const total = ORDER.reduce((n, [k]) => n + parts[k], 0);
  if (!total) return <div role="img" aria-label={words} className="h-[6px] rounded-full border border-dashed border-line-2" />;
  return (
    <div role="img" aria-label={words} className="flex h-[6px] gap-[2px] rounded-full overflow-hidden">
      {ORDER.filter(([k]) => parts[k] > 0).map(([k, colour]) => (
        <span key={k} className={colour} style={{ flexGrow: parts[k] }} />
      ))}
    </div>
  );
}
