import { useRef, useState, type KeyboardEvent } from "react";

/** A row of tabs (Build's Step | Assistant): the selected one underlined in the now colour.
 *  Arrow keys move between them, as a tab list's do. */
export function Tabs<const T extends string>({ tabs, value, onChange, label }: {
  /** A tab's `hint` shows under it on hover and focus: why it rests, what it does. */
  tabs: { id: T; label: string; hint?: string }[];
  value: T;
  onChange: (id: T) => void;
  label: string;
}) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const [hinting, setHinting] = useState<T | null>(null);
  const move = (event: KeyboardEvent, index: number) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    const jump = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : null;
    if (!step && jump === null) return;
    event.preventDefault();
    const next = jump ?? (index + step + tabs.length) % tabs.length;
    onChange(tabs[next].id);
    refs.current[next]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} className="relative flex border-b border-line">
      {tabs.map((tab, index) => {
        const on = tab.id === value;
        return (
          <button key={tab.id} ref={(el) => { refs.current[index] = el; }} type="button" role="tab"
                  aria-selected={on} tabIndex={on ? 0 : -1}
                  onClick={() => onChange(tab.id)} onKeyDown={(event) => move(event, index)}
                  onMouseEnter={tab.hint ? () => setHinting(tab.id) : undefined} onMouseLeave={tab.hint ? () => setHinting(null) : undefined}
                  onFocus={tab.hint ? () => setHinting(tab.id) : undefined} onBlur={tab.hint ? () => setHinting(null) : undefined}
                  className={`flex-1 h-10 border-0 border-b-2 bg-transparent text-[13.5px] font-semibold cursor-pointer
                              focus-visible:shadow-[var(--ring)]
                              ${on ? "text-now-ink border-now" : "text-ink-3 border-transparent hover:text-ink"}`}>
            {tab.label}
            {tab.hint && <span aria-hidden className="inline-block w-[6px] h-[6px] ml-[7px] mb-[1px] rounded-full bg-line-2 align-middle" />}
          </button>
        );
      })}
      {hinting && (
        <span role="tooltip" className="absolute right-0 top-[44px] z-30 w-[262px] px-[14px] py-3 rounded-panel bg-ink text-surface text-[12px] leading-[1.5] shadow-e2 pointer-events-none">
          {tabs.find((t) => t.id === hinting)?.hint}
        </span>
      )}
    </div>
  );
}
