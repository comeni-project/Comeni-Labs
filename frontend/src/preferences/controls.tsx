import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";

import { get } from "../api/client";
import type { components } from "../api/schema";
import { Collection } from "./Collection";
import { ModelConnections } from "./ModelConnections";
import { ModelPicker } from "./ModelPicker";
import { Report } from "./Report";
import { Runners, Sources } from "./Runners";
import { modelName } from "./providers";
import { FIELD } from "./shared";
import { LastCleared } from "./LastCleared";
import type { Entry, Menu, Server } from "./usePreferences";

/** How a setting is drawn (#695): one component per control, in one registry. The catalogue
 *  declares each setting's control (`Control` in comeni-core); the row looks it up here and
 *  never asks which setting it is drawing. A control this page does not know is drawn as a
 *  report, so a newer server never breaks an older page. */

export type Control = components["schemas"]["Setting"]["control"];
/** `done` is called once the server has accepted the value: a control that must not move on
 *  before then (the secret editor) waits for it. */
export type Write = (value: unknown, done?: () => void) => void;
export type ControlProps = { entry: Entry; value: unknown; disabled: boolean; onWrite: Write; menu?: Menu };

interface Drawn {
  draw: (props: ControlProps) => ReactNode;
  /** Drawn on the label's line (label · control · status) rather than under it. */
  inline: boolean;
  /** Has a default worth going back to, so a changed value offers Reset. */
  resettable: boolean;
  /** The value in a few words, for a summary tile at the top of Settings (#696). */
  summary: (entry: Entry) => string;
  /** Draws the server's note itself, so the row does not repeat it under the label. */
  ownsNote?: boolean;
  /** What the tile asks of a person when the value says something is missing (#696). */
  prompt?: (entry: Entry) => string | null;
  /** Drawn once above a group of rows with this control (the timeline's axis and sweep line). */
  groupHead?: (props: { entry: Entry; served: Server }) => ReactNode;
}

const options = (entry: Entry) => entry.setting.options ?? [];
const picked = (entry: Entry) =>
  options(entry).find((o) => o.value === entry.shown.value)?.label ?? String(entry.shown.value ?? "—");
const records = (entry: Entry) => (Array.isArray(entry.shown.value) ? entry.shown.value.length : 0);
const plain = (entry: Entry) => (entry.shown.value == null || entry.shown.value === "" ? "—" : String(entry.shown.value));

export const CONTROLS: Record<NonNullable<Control>, Drawn> = {
  segmented: { draw: (p) => <Segmented {...p} />, inline: false, resettable: true, summary: picked },
  cards: { draw: (p) => <Cards {...p} />, inline: false, resettable: true, summary: picked },
  previews: { draw: (p) => <Previews {...p} />, inline: false, resettable: true, summary: picked },
  sentence: { draw: (p) => <Sentence {...p} />, inline: true, resettable: true, summary: picked },
  timeline: { draw: (p) => <Timeline {...p} />, inline: false, resettable: true, summary: picked,
              groupHead: ({ entry, served }) => <><LastCleared served={served} /><TimelineAxis entry={entry} /></> },
  toggle: { draw: (p) => <Toggle {...p} />, inline: true, resettable: true,
            summary: (e) => (e.shown.value === true ? "On" : "Off") },
  text: { draw: (p) => <Typed key={String(p.value)} {...p} />, inline: true, resettable: true, summary: plain },
  number: { draw: (p) => <Typed key={String(p.value)} {...p} numeric />, inline: true, resettable: true, summary: plain },
  secret: { draw: (p) => <Secret {...p} />, inline: true, resettable: false,
            summary: (e) => (e.shown.set ? "Set" : "Not set") },
  model: { draw: (p) => (p.menu ? <ModelPicker entry={p.entry} menu={p.menu} onWrite={p.onWrite} /> : null),
           inline: true, resettable: true,
           summary: (e) => {
             const v = e.shown.value as { model?: string } | null;
             return v && typeof v === "object" && v.model ? modelName(v.model) : "Not set up yet";
           },
           prompt: (e) => (e.shown.value ? null : "Add a connection") },
  report: { draw: (p) => <Reported {...p} />, inline: true, resettable: false, summary: plain },
  collection: { draw: (p) => <Collection entry={p.entry} onWrite={p.onWrite} />, inline: false, resettable: false,
                summary: (e) => (records(e) ? `${records(e)} added` : "None yet") },
  connections: { draw: (p) => <ModelConnections entry={p.entry} menu={p.menu} />, inline: false, resettable: false,
                 summary: (e) => (records(e) ? `${records(e)} connected` : "None yet") },
  runners: { draw: (p) => <Runners entry={p.entry} onWrite={p.onWrite} />, inline: false, resettable: false,
             summary: (e) => {
               const places = (Array.isArray(e.shown.value) ? e.shown.value : []) as { label?: string; name?: string }[];
               if (!places.length) return "This computer";
               return places.length === 1 ? `This computer and ${places[0].label || places[0].name}` : `This computer and ${places.length} other places`;
             } },
  release: { draw: (p) => <Release {...p} />, inline: false, resettable: true, summary: plain, ownsNote: true },
  sources: { draw: (p) => <Sources entry={p.entry} onWrite={p.onWrite} />, inline: false, resettable: false,
             summary: (e) => (records(e) ? `${records(e)} added` : "None yet") },
};

/** The control for a setting; a report for one this page does not know. */
export function drawnFor(entry: Entry): Drawn {
  return CONTROLS[entry.setting.control as NonNullable<Control>] ?? CONTROLS.report;
}


/** A row of options, one picked. The radio sits inside each segment's label, so a keyboard and a
 *  screen reader meet a plain radio group; a greyed setting is drawn dashed rather than only
 *  faded. An option that is designed and not built is drawn the same way, with why under it. */
function Segmented({ entry, value, disabled, onWrite }: ControlProps) {
  const { setting } = entry;
  const designed = options(entry).filter((option) => option.designed);
  return (
    <div className="flex flex-col gap-[4px] max-w-full">
      <div role="radiogroup" aria-label={setting.label}
           className={`segmented flex flex-col md:inline-flex md:flex-row md:flex-wrap w-fit max-w-full
                       rounded-control border border-line-2 ${disabled ? "border-dashed" : ""}`}>
        {options(entry).map((option) => {
          const on = value === option.value;
          const off = disabled || Boolean(option.designed);
          return (
            <label key={option.value}
                   className={`relative px-[12px] py-[8px] min-h-[44px] md:min-h-0 flex items-center
                               text-[12px] border-b last:border-b-0 md:border-b-0 md:border-r
                               md:last:border-r-0 border-line-2
                               ${off ? "border-dashed cursor-not-allowed" : "cursor-pointer"}
                               ${on ? "bg-hover text-ink" : "text-ink-3"}
                               ${!off && !on ? "hover:text-ink" : ""}
                               has-[:focus-visible]:shadow-[var(--ring)]`}>
              <input type="radio" className="sr-only" name={setting.key} value={option.value}
                     checked={on} disabled={off} onChange={() => onWrite(option.value)} />
              {option.label}
            </label>
          );
        })}
      </div>
      {designed.map((option) => (
        <p key={option.value} className="text-[11px] text-ink-3">{option.label}: {option.designed}</p>
      ))}
    </div>
  );
}

/** A few options as cards, each with the line its declaration gives (Pacing). */
function Cards({ entry, value, disabled, onWrite }: ControlProps) {
  return (
    <div role="radiogroup" aria-label={entry.setting.label}
         className="grid gap-[10px] [grid-template-columns:repeat(auto-fit,minmax(180px,1fr))]">
      {options(entry).map((option) => {
        const on = value === option.value;
        const off = disabled || Boolean(option.designed);
        return (
          <label key={option.value}
                 className={`flex flex-col gap-[4px] px-[14px] py-[12px] rounded-control border text-left
                             transition-colors has-[:focus-visible]:shadow-[var(--ring)]
                             ${on ? "border-now bg-now-soft" : "border-line bg-surface hover:border-line-2"}
                             ${off ? "cursor-not-allowed border-dashed" : "cursor-pointer"}`}>
            <input type="radio" className="sr-only" name={entry.setting.key} value={option.value}
                   checked={on} disabled={off} onChange={() => onWrite(option.value)} />
            <span className="text-[13.5px] font-semibold text-ink">{option.label}</span>
            {option.description && <span className="text-[12.5px] text-ink-2">{option.description}</span>}
          </label>
        );
      })}
    </div>
  );
}

/** Options shown as pictures of themselves: each theme as a small page in its own ground. */
function Previews({ entry, value, disabled, onWrite }: ControlProps) {
  return (
    <div role="radiogroup" aria-label={entry.setting.label} className="flex flex-wrap gap-[12px]">
      {options(entry).map((option) => {
        const on = value === option.value;
        return (
          <label key={option.value}
                 className={`flex flex-col gap-[6px] items-start ${disabled ? "cursor-not-allowed" : "cursor-pointer"}
                             has-[:focus-visible]:[&>span:first-of-type]:shadow-[var(--ring)]`}>
            <input type="radio" className="sr-only" name={entry.setting.key} value={option.value}
                   checked={on} disabled={disabled} onChange={() => onWrite(option.value)} />
            <span aria-hidden className={`theme-preview theme-preview-${option.value} w-[112px] h-[64px] rounded-control border-2
                                          ${on ? "border-now" : "border-line-2"}`} />
            <span className={`text-[12.5px] ${on ? "text-ink font-semibold" : "text-ink-2"}`}>{option.label}</span>
          </label>
        );
      })}
    </div>
  );
}

/** A point on one time axis (#700): the options, in time order, as points on a track, and a bar
 *  from the start to the point picked, so every kind of file on the page lines up. The last point
 *  is *forever*, drawn as a quiet bar. An option not offered here is a greyed point, with why. Under
 *  the track, what the point means for the files, in the option's own words. */
function Timeline({ entry, value, disabled, onWrite }: ControlProps) {
  const points = options(entry);
  const at = Math.max(0, points.findIndex((o) => o.value === value));
  const forever = at === points.length - 1;
  const said = points[at]?.description ?? points[at]?.label ?? "";
  return (
    <div className="flex flex-col gap-[8px]">
      <div role="radiogroup" aria-label={entry.setting.label} className="timeline"
           style={{ gridTemplateColumns: `repeat(${points.length}, minmax(0, 1fr))` }}>
        <span aria-hidden className="timeline-track" style={{ left: `${50 / points.length}%`, right: `${50 / points.length}%` }} />
        <span aria-hidden className={`timeline-bar ${forever ? "timeline-bar-forever" : ""}`}
              style={{ width: `${((at + 0.5) / points.length) * 100}%` }} />
        {points.map((point, i) => {
          const off = disabled || Boolean(point.designed);
          return (
            <label key={point.value} title={point.designed ? `${point.label}: ${point.designed}` : point.label}
                   className={`timeline-point ${off ? "cursor-not-allowed" : "cursor-pointer"}`}>
              <input type="radio" className="sr-only" name={entry.setting.key} value={point.value}
                     checked={i === at} disabled={off} onChange={() => onWrite(point.value)} />
              <span aria-hidden className={`timeline-dot ${i === at ? "is-on" : i < at ? "is-before" : ""} ${point.designed ? "is-off" : ""}`} />
              <span className="sr-only">{point.label}{point.designed ? `: ${point.designed}` : ""}</span>
            </label>
          );
        })}
      </div>
      <span className="text-secondary text-ink-2">{said.charAt(0).toUpperCase() + said.slice(1)}</span>
    </div>
  );
}

/** The axis's names, once above a group of timelines (#700), lined up with their points. */
function TimelineAxis({ entry }: { entry: Entry }) {
  const points = options(entry);
  return (
    <div aria-hidden className="timeline-axis grid pt-[14px] text-[11.5px] text-ink-3"
         style={{ gridTemplateColumns: `repeat(${points.length}, minmax(0, 1fr))` }}>
      {points.map((p) => <span key={p.value} className="text-center">{p.label}</span>)}
    </div>
  );
}

/** Which registry release to build with (#701): the server's sentence about the release in use,
 *  its one offer as a button (*Stop updating* or *Update again*), and a field for another version
 *  on request. */
function Release(props: ControlProps) {
  const { entry, disabled, onWrite } = props;
  const [other, setOther] = useState(false);
  return (
    <div className="flex flex-col gap-[10px]">
      <div className="flex items-center gap-[12px] flex-wrap">
        {entry.shown.note && <span className="flex-1 min-w-[220px] text-[14px] text-ink">{entry.shown.note}</span>}
        {(entry.shown.offers ?? []).map((offer) => (
          <button key={offer.label} type="button" disabled={disabled} onClick={() => onWrite(offer.value)}
                  className="h-[34px] px-[14px] rounded-button border border-line-2 bg-surface text-[13px] font-semibold text-ink cursor-pointer hover:bg-hover">
            {offer.label}
          </button>
        ))}
      </div>
      {other ? <Typed key={String(props.value)} {...props} />
        : <button type="button" onClick={() => setOther(true)} disabled={disabled}
                  className="self-start border-0 bg-transparent p-0 text-[12.5px] text-ink-3 cursor-pointer hover:text-ink">Use another version</button>}
    </div>
  );
}

/** The label is a sentence and the options a select inside it (*Mark a run as lost if it sends
 *  no updates for [30 minutes]*). */
function Sentence({ entry, value, disabled, onWrite }: ControlProps) {
  return (
    <select id={entry.setting.key} aria-label={entry.setting.label} value={String(value ?? "")}
            disabled={disabled} onChange={(e) => onWrite(e.target.value)} className={`${FIELD} w-auto`}>
      {options(entry).map((option) => (
        <option key={option.value} value={option.value} disabled={Boolean(option.designed)}>{option.label}</option>
      ))}
    </select>
  );
}

function Toggle({ entry, value, disabled, onWrite }: ControlProps) {
  return (
    <input id={entry.setting.key} type="checkbox" className="setting-toggle" aria-label={entry.setting.label}
           checked={value === true} disabled={disabled} onChange={(event) => onWrite(event.target.checked)} />
  );
}

/** Text or a number, written on blur or Enter. Keyed by the server's value: a refused or
 *  normalised save reloads the menu, and the field shows what the server holds. */
function Typed({ entry, value, disabled, onWrite, numeric = false }: ControlProps & { numeric?: boolean }) {
  const [draft, setDraft] = useState(value === null ? "" : String(value));
  const commit = () => {
    if (draft === String(value ?? "")) return;
    onWrite(numeric ? Number(draft) : draft);
  };
  return (
    <input id={entry.setting.key} type={numeric ? "number" : "text"}
           min={numeric ? entry.setting.minimum ?? undefined : undefined}
           max={numeric ? entry.setting.maximum ?? undefined : undefined}
           aria-label={entry.setting.label} value={draft} disabled={disabled}
           onChange={(event) => setDraft(event.target.value)} onBlur={commit}
           onKeyDown={(event) => event.key === "Enter" && commit()} className={FIELD} />
  );
}

/** A secret, shown by its last four. Derived from the server's `set`: a secret the server stops
 *  showing as set opens the editor again, and the editor closes only once a save is accepted. */
function Secret({ entry, disabled, onWrite }: ControlProps) {
  const set = entry.shown.set === true;
  const last4 = entry.shown.last4 ?? null;
  const [replacing, setReplacing] = useState(false);
  const [draft, setDraft] = useState("");
  if (set && !replacing) {
    return (
      <span className="flex items-center gap-[12px] text-secondary text-ink-2">
        {last4 ? `Set, ending ${last4}` : "Set"}
        <button type="button" disabled={disabled} onClick={() => setReplacing(true)}
                className="bg-transparent text-now-ink cursor-pointer">Replace</button>
      </span>
    );
  }
  return (
    <span className="flex items-center gap-[8px]">
      <input id={entry.setting.key} type="password" autoComplete="off" aria-label={entry.setting.label}
             value={draft} disabled={disabled} onChange={(event) => setDraft(event.target.value)} className={FIELD} />
      <button type="button" disabled={disabled || !draft}
              onClick={() => onWrite(draft, () => { setDraft(""); setReplacing(false); })}
              className="bg-transparent text-now-ink cursor-pointer">Save</button>
    </span>
  );
}

/** A value the server reports, with its slower check where it has one (`shown.checks`), asked
 *  after the menu so an unreachable model server holds only this row. */
function Reported({ entry, value }: ControlProps) {
  if (entry.shown.checks) {
    return <span className="flex flex-col gap-[2px]"><Report value={value} /><Checked settingKey={entry.setting.key} /></span>;
  }
  return <Report value={value} />;
}

function Checked({ settingKey }: { settingKey: string }) {
  const check = useQuery({
    queryKey: ["settings", "check", settingKey],
    queryFn: () => get<{ says: string }>(`/settings/${encodeURIComponent(settingKey)}/check`),
    retry: false,
  });
  return (
    <span role="status" className="text-[12px] text-ink-3">
      {check.isPending ? "checking…" : check.error ? "could not be checked" : check.data?.says}
    </span>
  );
}
