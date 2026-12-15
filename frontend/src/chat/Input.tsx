import { useState } from "react";
import { Link } from "react-router";

import { ContextRing } from "./ContextRing";

export type Mentionable = { id: string; label: string; hint: string };

const MODES = {
  review_after: { label: "Review after", says: "The agent changes the pipeline; every choice it makes is marked for your review." },
  ask_first: { label: "Ask first", says: "The agent asks before each change, and waits for you to allow it." },
};

/** What `/` offers: commands the chat understands. */
const COMMANDS = [{ name: "/compact", hint: "Summarise this chat to free up its context" }];

/** **The input** (audit, "The input"): one box whose placeholder teaches its shortcut; above the
 *  text, what the person pointed at, as badges; along its bottom, `+` to point, the model the
 *  builder talks to (changed in Settings), and send, which is Stop while the agent works and the
 *  box is empty. The ring above says how full the context is. `@` and `+` open one menu of the
 *  pipeline's steps and settings; a choice is sent as its id. */
export function Input({ value, onChange, onSend, onStop, working, disabled = false, model, usage, mentionable,
  mode, onMode,
  placeholder = "Ask anything · @ to point at a step · / for commands" }: {
  value: string;
  onChange: (text: string) => void;
  onSend: (text: string, mentions: string[]) => void;
  onStop: () => void;
  working: boolean;
  disabled?: boolean;
  model: string | null;
  usage: { input: number; window: number | null } | null;
  mentionable: Mentionable[];
  /** Whether the agent asks before it changes the pipeline; no switch when not given. */
  mode?: "review_after" | "ask_first";
  onMode?: (mode: "review_after" | "ask_first") => void;
  placeholder?: string;
}) {
  const [picking, setPicking] = useState(false);
  const [pointed, setPointed] = useState<Mentionable[]>([]);
  const [menu, setMenu] = useState<string | null>(null);
  const at = value.lastIndexOf("@");
  const typing = at >= 0 && (at === 0 || /\s/.test(value[at - 1])) && !/\s/.test(value.slice(at + 1));
  const query = (menu ?? (typing ? value.slice(at + 1) : null))?.toLowerCase() ?? null;
  const offered = query === null ? [] : mentionable
    .filter((m) => !pointed.some((p) => p.id === m.id))
    .filter((m) => `${m.label} ${m.id}`.toLowerCase().includes(query))
    .slice(0, 8);

  // `/` at the start, typed part of a command and not all of it: the commands that match.
  const commands = value.startsWith("/") && !/\s/.test(value)
    ? COMMANDS.filter((c) => c.name.startsWith(value) && c.name !== value) : [];

  const point = (m: Mentionable) => {
    setPointed((had) => [...had, m]);
    if (menu === null && typing) onChange(value.slice(0, at));
    setMenu(null);
  };
  const send = () => {
    const text = value.trim();
    if (!text || disabled) return;
    onSend(text, pointed.map((p) => p.id));
    setPointed([]);
  };
  const stopping = working && value.trim() === "";

  return (
    <div className="flex flex-col gap-[6px]">
      {usage && (
        <div className="flex justify-end px-[4px]"><ContextRing input={usage.input} window={usage.window} /></div>
      )}
      <form aria-label="say something" onSubmit={(e) => { e.preventDefault(); send(); }}
            className="relative flex flex-col gap-[6px] px-[12px] pt-[10px] pb-[8px] border rounded-panel
                       focus-within:border-[var(--now)] focus-within:shadow-[0_0_0_3px_var(--now-soft)]"
            style={{ background: "var(--surface)", borderColor: "var(--line-2)" }}>
        {pointed.length > 0 && (
          <div className="flex flex-wrap gap-[6px]">
            {pointed.map((m) => (
              <span key={m.id} data-testid={`mention-${m.id}`}
                    className="inline-flex items-center gap-[4px] pl-[8px] pr-[4px] rounded-full border font-data text-[11px] text-now-ink"
                    style={{ borderColor: "var(--now-line)" }}>
                {m.label}
                <button type="button" aria-label={`Remove ${m.label}`} onClick={() => setPointed((had) => had.filter((p) => p.id !== m.id))}
                        className="bg-transparent border-0 p-0 px-[2px] cursor-pointer text-ink-3 hover:text-ink">×</button>
              </span>
            ))}
          </div>
        )}
        <textarea data-testid="composer" aria-label={placeholder} rows={1} value={value} disabled={disabled}
                  placeholder={placeholder}
                  onChange={(e) => onChange(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") setMenu(null);
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      if (commands.length > 0) onChange(commands[0].name);
                      else if (offered.length > 0) point(offered[0]);
                      else send();
                    }
                  }}
                  className="resize-none bg-transparent border-0 outline-none text-[14px] leading-[1.45] text-ink
                             placeholder:text-ink-3 [field-sizing:content] max-h-[140px] min-h-[24px]" />
        <div className="flex items-center gap-[8px]">
          <button type="button" aria-label="Point at a step or setting" onClick={() => setMenu(menu === null ? "" : null)}
                  className="grid place-items-center w-[26px] h-[26px] p-0 rounded-control border-0 bg-transparent
                             text-ink-3 cursor-pointer hover:text-ink hover:bg-[var(--hover)] focus-visible:shadow-[var(--ring)]">
            <svg aria-hidden width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6"
                 strokeLinecap="round"><path d="M8 3v10M3 8h10" /></svg>
          </button>
          {model && (
            <Link to="/settings" title="The model the builder talks to; change it in Settings"
                  className="text-[12px] text-ink-3 no-underline hover:text-ink truncate">{model}</Link>
          )}
          <span className="flex-1" />
          {mode && onMode && (
            <span className="relative">
              <button type="button" aria-haspopup="menu" aria-expanded={picking} onClick={() => setPicking(!picking)}
                      title="Whether the agent asks before it changes the pipeline"
                      className={`bg-transparent border-0 p-0 text-[12px] cursor-pointer ${mode === "ask_first" ? "text-needs-you-ink" : "text-ink-3 hover:text-ink"}`}>
                {MODES[mode].label} ▾
              </button>
              {picking && (
                <ul role="menu" className="absolute right-0 bottom-full mb-[6px] m-0 p-[4px] list-none w-[260px] rounded-panel border border-line shadow-[var(--e2)] flex flex-col"
                    style={{ background: "var(--surface)" }}>
                  {(Object.keys(MODES) as (keyof typeof MODES)[]).map((key) => (
                    <li key={key} role="menuitemradio" aria-checked={mode === key} aria-label={MODES[key].label}
                        onClick={() => { onMode(key); setPicking(false); }}
                        className="flex flex-col gap-[2px] px-[8px] py-[6px] rounded-control cursor-pointer hover:bg-[var(--hover)]">
                      <span className="text-[12.5px] font-semibold text-ink">{mode === key ? "✓ " : ""}{MODES[key].label}</span>
                      <span className="text-[11.5px] text-ink-3">{MODES[key].says}</span>
                    </li>
                  ))}
                </ul>
              )}
            </span>
          )}
          {stopping ? (
            <button type="button" aria-label="Stop" onClick={onStop}
                    className="grid place-items-center w-[30px] h-[30px] p-0 rounded-full border-0 cursor-pointer
                               bg-action text-on-action shadow-raise focus-visible:shadow-[var(--ring)]">
              <svg aria-hidden width="10" height="10" viewBox="0 0 10 10"><rect width="10" height="10" rx="2" fill="currentColor" /></svg>
            </button>
          ) : (
            <button type="submit" aria-label="Send" disabled={disabled || value.trim() === ""}
                    className="grid place-items-center w-[30px] h-[30px] p-0 rounded-full border-0 cursor-pointer
                               bg-action text-on-action shadow-raise disabled:opacity-40 disabled:cursor-not-allowed focus-visible:shadow-[var(--ring)]">
              <svg aria-hidden width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor"
                   strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M8 13V3M3.5 7.5 8 3l4.5 4.5" /></svg>
            </button>
          )}
        </div>
        {commands.length > 0 && (
          <ul role="listbox" aria-label="commands"
              className="absolute left-[8px] right-[8px] bottom-full mb-[6px] m-0 p-[4px] list-none rounded-panel border border-line
                         shadow-[var(--e2)] flex flex-col"
              style={{ background: "var(--surface)" }}>
            {commands.map((c) => (
              <li key={c.name} role="option" aria-selected={false} aria-label={`${c.name} ${c.hint}`}
                  onMouseDown={(e) => e.preventDefault()} onClick={() => onChange(c.name)}
                  className="flex items-baseline gap-[8px] px-[8px] py-[5px] rounded-control cursor-pointer hover:bg-[var(--hover)]">
                <span className="font-data text-[12px] text-ink">{c.name}</span>
                <span className="text-[11px] text-ink-3">{c.hint}</span>
              </li>
            ))}
          </ul>
        )}
        {offered.length > 0 && (
          <ul role="listbox" aria-label="point at"
              className="absolute left-[8px] right-[8px] bottom-full mb-[6px] m-0 p-[4px] list-none rounded-panel border border-line
                         shadow-[var(--e2)] flex flex-col max-h-[240px] overflow-y-auto"
              style={{ background: "var(--surface)" }}>
            {offered.map((m) => (
              <li key={m.id} role="option" aria-selected={false} aria-label={`${m.label} ${m.hint}`}
                  onMouseDown={(e) => e.preventDefault()} onClick={() => point(m)}
                  className="flex items-baseline gap-[8px] px-[8px] py-[5px] rounded-control cursor-pointer hover:bg-[var(--hover)]">
                <span className="font-data text-[12px] text-ink">{m.label}</span>
                <span className="text-[11px] text-ink-3">{m.hint}</span>
              </li>
            ))}
          </ul>
        )}
      </form>
    </div>
  );
}
