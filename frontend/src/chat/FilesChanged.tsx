import { useEffect, useMemo, useRef, useState } from "react";

import { Card } from "./Card";
import { lineDiff, runsOf } from "./diff";

type Fields = Record<string, unknown> | null;
type Change = { family: string; key: string; before: Fields; after: Fields; revision: string; because?: string | null };
export type ChangedBody = { since: number; added: number; removed: number; before: string; after: string; changes: Change[] };

const FAMILY: Record<string, string> = {
  parameter: "Setting", producer: "Tool for", want: "Wanted", input: "Input", role: "Role",
  exclusion: "Left out", source: "Source", optional_input: "Optional input", whole: "Kept whole",
  fact: "Fact",
};

/** Families a rule decides when nobody has: their absence is the rule's choice, not nothing. */
const RULED = new Set(["parameter", "producer", "source", "optional_input"]);

/** A subject's key as a person reads it: a site's type and states, not its stored JSON. */
function named(key: string): string {
  try {
    const site = JSON.parse(key) as { type_id?: string; states?: string[] };
    if (site && typeof site.type_id === "string") {
      return site.states?.length ? `${site.type_id} (${site.states.join(", ")})` : site.type_id;
    }
  } catch {
    // A plain key reads as it is.
  }
  return key;
}

/** A decision's value in a few words: what its family is about. */
function shown(family: string, fields: Fields): string {
  if (fields === null) return RULED.has(family) ? "the rule's choice" : "not set";
  const pick: Record<string, string> = {
    parameter: "value", producer: "contract", source: "producer", optional_input: "state", fact: "value",
  };
  if (pick[family] !== undefined) return String(fields[pick[family]] ?? "not set");
  if (family === "role") return fields.absent ? "off" : "on";
  if (family === "whole") return fields.whole ? "kept whole" : "in parts";
  if (family === "exclusion") return fields.excluded ? `${String(fields.contract)} left out` : "allowed";
  if (family === "want" || family === "input") {
    const states = (fields.states as string[] | undefined) ?? [];
    return `${fields.present ? "yes" : "no"}${states.length ? ` (${states.join(", ")})` : ""}`;
  }
  return JSON.stringify(fields);
}

/** **What a turn changed** (audit, "What a turn changed"): each decision the agent changed, its
 *  old value struck through and its new one highlighted, its reason, and Revoke; the whole turn
 *  taken back at once; and `pipeline.yml` itself with every change marked. A revoke puts back
 *  what was there before the turn, recorded as the person's. */
export function FilesChanged({ body, onRevoke, revocable }: {
  body: ChangedBody;
  onRevoke: (revisions: string[], since: number) => void;
  /** The revisions that can still be taken back; every one when not given. */
  revocable?: string[];
}) {
  const [open, setOpen] = useState(false);
  const count = body.changes.length;
  const can = (revision: string) => revocable === undefined || revocable.includes(revision);
  const all = body.changes.every((c) => can(c.revision));
  return (
    <Card icon="changed" title="Changed the pipeline"
          badge={<span className="ml-auto font-data text-[11px]">
            <span className="text-done-ink">+{body.added}</span> <span className="text-needs-you-ink">−{body.removed}</span>
          </span>}
          actions={<>
            {body.after && (
              <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
                      className="h-[28px] px-[10px] rounded-control border border-line-2 bg-surface text-[12px] font-semibold text-ink-2 cursor-pointer">
                {open ? "Hide the file" : "Show the file"}
              </button>
            )}
            {count > 1 && all && (
              <button type="button" onClick={() => onRevoke(body.changes.map((c) => c.revision), body.since)}
                      className="h-[28px] px-[10px] rounded-control border border-line-2 bg-surface text-[12px] font-semibold text-ink-2 cursor-pointer">
                Revoke all
              </button>
            )}
          </>}>
      <ul className="m-0 p-0 flex flex-col gap-[8px]">
        {body.changes.map((change) => {
          const label = `${FAMILY[change.family] ?? change.family} ${named(change.key)}`;
          return (
            <li key={change.revision} aria-label={label} className="list-none flex flex-col gap-[2px]">
              <div className="flex flex-wrap items-center gap-[6px] text-[12.5px]">
                <span className="px-[5px] rounded-xs bg-ai-soft text-ai text-[10.5px] font-semibold leading-[16px]">AI</span>
                <span className="text-ink">{label}</span>
                <span data-testid="before" className="font-data text-[11.5px] text-ink-3 line-through">{shown(change.family, change.before)}</span>
                <span aria-hidden className="text-ink-3">→</span>
                <span data-testid="after" className="font-data text-[11.5px] px-[4px] rounded-xs bg-done-soft text-ink">{shown(change.family, change.after)}</span>
                <span className="flex-1" />
                {can(change.revision) ? (
                  <button type="button" onClick={() => onRevoke([change.revision], body.since)}
                          className="bg-transparent border-0 p-0 text-[11.5px] text-ink-3 cursor-pointer hover:text-ink">
                    Revoke
                  </button>
                ) : <span className="text-[11.5px] text-ink-3">changed since</span>}
              </div>
              {change.because && <span className="text-[11.5px] text-ink-2 pl-[30px]">{change.because}</span>}
            </li>
          );
        })}
      </ul>
      {open && <FileDiff before={body.before} after={body.after} />}
    </Card>
  );
}

/** **The file, changed** (audit, the rendered diff): every line of `pipeline.yml`, removed ones
 *  struck through and added ones highlighted; a strip along the edge marks where each change
 *  is; "1 of N" with arrows steps through them, each landing in the upper third. */
function FileDiff({ before, after }: { before: string; after: string }) {
  const rows = useMemo(() => lineDiff(before, after), [before, after]);
  const runs = useMemo(() => runsOf(rows), [rows]);
  const [at, setAt] = useState(0);
  const scroller = useRef<HTMLDivElement>(null);
  const lines = useRef<(HTMLDivElement | null)[]>([]);
  useEffect(() => {
    const line = lines.current[runs[at]];
    const box = scroller.current;
    if (line && box) box.scrollTop = Math.max(0, line.offsetTop - box.clientHeight / 3);
  }, [at, runs]);
  const step = (by: number) => setAt((now) => (runs.length ? (now + by + runs.length) % runs.length : 0));
  return (
    <section aria-label="pipeline.yml, changed" className="flex flex-col gap-[6px]">
      <div className="flex items-center gap-[6px] text-[11.5px] text-ink-3">
        <span className="font-data">pipeline.yml</span>
        <span className="flex-1" />
        {runs.length > 0 && <>
          <button type="button" aria-label="Previous change" onClick={() => step(-1)}
                  className="bg-transparent border-0 p-0 px-[4px] cursor-pointer text-ink-3 hover:text-ink">↑</button>
          <span>{at + 1} of {runs.length}</span>
          <button type="button" aria-label="Next change" onClick={() => step(1)}
                  className="bg-transparent border-0 p-0 px-[4px] cursor-pointer text-ink-3 hover:text-ink">↓</button>
        </>}
      </div>
      <div className="relative flex rounded-control border border-line overflow-hidden" style={{ background: "var(--paper)" }}>
        <div aria-hidden className="relative w-[6px] shrink-0" style={{ background: "var(--line-soft)" }}>
          {runs.map((row, n) => (
            <span key={row} data-testid="change-mark" onClick={() => setAt(n)}
                  className="absolute left-0 w-[6px] h-[4px] cursor-pointer"
                  style={{ top: `${(row / Math.max(1, rows.length)) * 100}%`,
                           background: rows[row].kind === "added" ? "var(--done)" : "var(--needs-you)" }} />
          ))}
        </div>
        <div ref={scroller} className="flex-1 max-h-[320px] overflow-auto py-[4px] font-data text-[11.5px] leading-[1.55]">
          {rows.map((row, i) => (
            <div key={i} ref={(el) => { lines.current[i] = el; }} data-testid={row.kind === "same" ? undefined : row.kind}
                 className={`px-[8px] whitespace-pre ${row.kind === "removed" ? "line-through text-ink-3" : "text-ink"}`}
                 style={row.kind === "added" ? { background: "var(--done-soft)" }
                   : row.kind === "removed" ? { background: "var(--needs-you-soft)" } : undefined}>
              {row.text || " "}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
