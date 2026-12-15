import { useState } from "react";

import { summarize, type Step } from "./summary";

/** Tools that read or build rather than change: their steps carry no AI mark. */
const NOT_A_CHOICE = new Set([
  "read_goal", "read_pipeline", "read_step", "read_rules", "read_facts", "read_data", "list_vocabulary",
  "what_is_needed", "find_tools", "resolve", "compile", "name_pipeline",
]);

function note(step: Step, key: string): string | undefined {
  const from = (step.result?.note ?? step.call.note) as Record<string, unknown> | undefined;
  const value = from?.[key];
  return typeof value === "string" ? value : undefined;
}

/** **A run of steps, folded into one line** (audit, "A reply"): what it did by family, how many
 *  failed, and a chevron to open each step. While the turn is running it stays open, with the
 *  step in progress said live; once the turn ends it folds, so the answer leads. */
export function ActivityLine({ steps, thinkingMs, live, onStep }: {
  steps: Step[];
  thinkingMs: number;
  live: boolean;
  onStep?: (node: string) => void;
}) {
  const [open, setOpen] = useState(false);
  // A step with no result in a finished turn was held for the person (*Ask first*): it is not done.
  const held = live ? [] : steps.filter((s) => s.result === undefined);
  const done = live ? steps : steps.filter((s) => s.result !== undefined);
  const summary = summarize(done, thinkingMs);
  const waiting = held.length === 0 ? "" : `waiting for your OK on ${held.length === 1 ? "a change" : `${held.length} changes`}`;
  const joined = done.length === 0 && thinkingMs < 1000 ? waiting
    : [summary.text, waiting].filter(Boolean).join(", ");
  const text = joined ? joined[0].toUpperCase() + joined.slice(1) : summary.text;
  const { failed } = summary;
  const shown = live || open;
  return (
    <div className="flex flex-col gap-1 min-w-0" {...(live ? { role: "status", "aria-label": "working" } : {})}>
      {!live && (
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
                className="self-start flex items-center gap-[6px] bg-transparent border-0 p-0 text-left text-[12px]
                           text-ink-3 cursor-pointer hover:text-ink-2 focus-visible:shadow-[var(--ring)]">
          <svg aria-hidden width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor"
               strokeWidth="1.5" strokeLinejoin="round"><path d="M8 2 14 5 8 8 2 5z M2 8l6 3 6-3 M2 11l6 3 6-3" /></svg>
          <span>{text}</span>
          {failed > 0 && <span className="text-needs-you-ink">· {failed} failed</span>}
          <span aria-hidden className="inline-block w-[10px]">{open ? "▾" : "▸"}</span>
        </button>
      )}
      {shown && (
        <ol aria-label="steps" className="m-0 p-0 pl-[10px] flex flex-col gap-[3px] border-l"
            style={{ borderColor: "var(--line)" }}>
          {steps.map((step) => {
            const running = step.result === undefined;
            const node = running ? undefined : note(step, "node");
            const choice = !NOT_A_CHOICE.has(step.call.name);
            return (
              <li key={step.call.call_id} className="list-none flex flex-wrap items-center gap-[6px] text-[12px] leading-[1.45]">
                {running && !live ? (
                  <>
                    <span className="text-ink">{note(step, "label") ?? step.call.name}</span>
                    <span className="text-ink-3">— waits for your OK</span>
                  </>
                ) : running ? (
                  <>
                    <span aria-hidden className="agent-pulse shrink-0 w-[6px] h-[6px] rounded-full"
                          style={{ background: "var(--now)" }} />
                    <span className="text-ink">{note(step, "doing") ?? step.call.name}…</span>
                  </>
                ) : (
                  <>
                    {choice && step.result?.ok && (
                      <span className="px-[5px] rounded-xs bg-ai-soft text-ai text-[10.5px] font-semibold leading-[16px]">AI</span>
                    )}
                    <span className={step.result?.ok ? "text-ink-3" : "text-needs-you-ink"}>
                      {note(step, "label") ?? step.call.name}
                    </span>
                    {step.result?.refusal && <span className="text-ink-3">— {step.result.refusal}</span>}
                    {node && onStep && (
                      <button type="button" onClick={() => onStep(node)}
                              className="px-[6px] rounded-full border bg-transparent font-data text-[10.5px] text-now-ink
                                         cursor-pointer hover:bg-[var(--hover)] focus-visible:shadow-[var(--ring)]"
                              style={{ borderColor: "var(--now-line)" }}>
                        {node.toUpperCase()}
                      </button>
                    )}
                  </>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
