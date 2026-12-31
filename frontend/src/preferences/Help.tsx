import { useEffect, useId, useState } from "react";

/** The (?) beside a setting (#697, board V3): what it is, *If you change it*, and the default.
 *
 * Opens on hover, on keyboard focus and on a tap (a touch screen has no hover), and closes on
 * Escape, on leaving and on blur. The card is a tooltip the button is described by. The words are
 * the API's: `description` and `consequence` from the declaration (#694), `reason` from the closed
 * list of reasons, the default worded by the setting's control.
 */
export function Help({
  label, description, consequence, defaultWords, reason, locked = true,
}: {
  label: string; description: string; consequence?: string | null; defaultWords?: string | null;
  reason?: string | null; locked?: boolean;
}) {
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const [tapped, setTapped] = useState(false);
  const open = hovered || focused || tapped;
  const id = useId();

  useEffect(() => {
    if (!open) return;
    // **In the capture phase, and marked**: one Escape closes this card and nothing behind it.
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      setHovered(false); setFocused(false); setTapped(false);
    };
    document.addEventListener("keydown", escape, true);
    return () => document.removeEventListener("keydown", escape, true);
  }, [open]);

  return (
    <span className="inline-block" onMouseEnter={() => setHovered(true)} onMouseLeave={() => setHovered(false)}>
      <button type="button" aria-label={`About ${label}`} aria-describedby={open ? id : undefined}
              onClick={() => setTapped(!tapped)} onFocus={() => setFocused(true)}
              onBlur={() => { setFocused(false); setTapped(false); }}
              className="help-q inline-flex items-center justify-center w-[18px] h-[18px] p-0 rounded-full border border-line-2
                         bg-transparent text-[11px] font-semibold leading-none text-ink-3 cursor-help
                         hover:border-ink-3 hover:text-ink focus-visible:shadow-[var(--ring)] outline-none">
        ?
      </button>
      {open && (
        <span id={id} role="tooltip"
              // **Anchored to the row, not to the (?)** (review I-5): the row is `relative`, so the
              // card starts at its edge and is never wider than it, even on a 390px screen.
              className="settle absolute left-0 top-full z-20 mt-[6px] w-[360px] max-w-[min(360px,100%)] flex flex-col gap-[8px]
                         border border-line-2 bg-surface rounded-panel px-[14px] py-[12px] shadow-e3
                         text-[13px] leading-[1.55] text-ink-2 font-normal text-left">
          <span className="text-ink">{description}</span>
          {consequence && <span><span className="text-measured-ink font-semibold">If you change it: </span>{consequence}</span>}
          {defaultWords && <span className="text-ink-3">Default: {defaultWords}</span>}
          {reason && (
            <span>
              {/* Only a locked setting is greyed; an unlocked one can carry a note (review I-4). */}
              {locked && <strong className="text-ink">Why it is greyed out: </strong>}
              {reason}
            </span>
          )}
        </span>
      )}
    </span>
  );
}
