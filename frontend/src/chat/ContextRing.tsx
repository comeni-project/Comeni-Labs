const RADIUS = 6;
const AROUND = 2 * Math.PI * RADIUS;
const WARN = 0.85;

export function tokens(n: number): string {
  if (n >= 1_000_000) return `${+(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1000) return `${+(n / 1000).toFixed(1)}k`;
  return String(n);
}

/** **How full the context is** (audit, "The input"): a ring that fills with the last model call's
 *  input over the model's window, turning to *needs you* from 85%. Without a known window, the
 *  count alone. Its words are in its title, for a pointer and a screen reader alike. */
export function ContextRing({ input, window }: { input: number; window: number | null }) {
  const fraction = window ? Math.min(1, input / window) : 0;
  const warn = fraction >= WARN;
  const title = window
    ? `${tokens(input)} / ${tokens(window)} tokens (${Math.round(fraction * 100)}%)`
    : `${tokens(input)} tokens`;
  return (
    <span role="img" aria-label={`context: ${title}`} title={title} data-warn={String(warn)}
          className={`inline-flex items-center gap-[6px] text-[11px] ${warn ? "text-needs-you-ink" : "text-ink-3"}`}>
      {window ? (
        <svg aria-hidden width="16" height="16" viewBox="0 0 16 16" className="-rotate-90">
          <circle cx="8" cy="8" r={RADIUS} fill="none" stroke="currentColor" strokeWidth="2" opacity="0.2" />
          <circle cx="8" cy="8" r={RADIUS} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
                  strokeDasharray={AROUND} strokeDashoffset={AROUND * (1 - fraction)} />
        </svg>
      ) : <span className="font-data">{tokens(input)}</span>}
    </span>
  );
}
