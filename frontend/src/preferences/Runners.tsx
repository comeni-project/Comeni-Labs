import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { get as fromWiener, post as toWiener } from "../wiener/api/client";
import type { components as wiener } from "../wiener/api/schema";
import type { Entry } from "./usePreferences";
import { ago } from "../format";
import { useWienerKinds } from "../wiener/kinds";

type RunnersPage = wiener["schemas"]["RunnersPage"];
type SourcesPage = wiener["schemas"]["SourcesPage"];
type Checked = wiener["schemas"]["Checked"];

/** One row of the list, whatever the collection: a runner or a cloud data source. */
type Item = { name: string; label: string; kind: string; kindLabel: string; summary: string;
              local?: boolean; checked_at?: string | null; problems: string[] };

/** **What differs between the collections one editor serves** (#618, #516): the words, the kinds
 *  and their fields, and where the list and its checks are. Everything else is the same editor. */
export type Spec = {
  noun: string; adding: string; empty: string; ariaList: string;
  /** After *Add*, how the kind is chosen: a card per kind to pick from first (places to run,
   *  #699), or in the form itself (cloud data). */
  addAs: "cards" | "button";
  kinds: { id: string; label: string; says: string; fields: string[] }[];
  common: string[]; multiline: Set<string>;
  listPath: string; queryKey: string; checkPath: (name: string) => string; checkUnsavedPath: string;
  items: (page: unknown) => { items: Item[]; unusable: { name: string; why: string[] }[] };
};
type Field = { key: string; label: string; description: string; kind: string; default?: unknown;
               options?: { value: string; label: string }[] };
type Stored = { [field: string]: unknown };
type Secret = { set?: boolean; last4?: string | null };

/** The fields every kind of place shares. Each kind's own come from Wiener (`readWienerKinds`),
 *  read from its config, so the form shows only those (#618). */
export const COMMON = ["name", "label"];

export const RUNNERS_SPEC: Spec = {
  noun: "place to run", adding: "Add a place to run", ariaList: "Places to run", addAs: "cards",
  empty: "",
  kinds: [], common: COMMON, multiline: new Set(["host_key", "private_key"]),
  listPath: "/api/wiener/runners", queryKey: "runners", checkPath: (n) => `/api/wiener/runners/${encodeURIComponent(n)}/check`,
  checkUnsavedPath: "/api/wiener/runners/check",
  items: (page) => {
    const p = page as RunnersPage | undefined;
    return { items: (p?.runners ?? []).map((r) => ({ ...r, local: !r.remote, kindLabel: r.kind_label,
               summary: `${r.summary}${r.destination ? ` · copies to ${r.destination}` : ""}` })),
             unusable: p?.unusable ?? [] };
  },
};

/** `running.sources` (#516): buckets and containers a lab's data already sits in, read in place.
 *  Its kinds, like the runners', come from Wiener. */
export const SOURCES_SPEC: Spec = {
  noun: "cloud source", adding: "Add cloud data", ariaList: "Cloud data", addAs: "button",
  empty: "No cloud data yet.",
  kinds: [], common: COMMON, multiline: new Set(),
  listPath: "/api/wiener/sources", queryKey: "sources", checkPath: (n) => `/api/wiener/sources/${encodeURIComponent(n)}/check`,
  checkUnsavedPath: "/api/wiener/sources/check",
  items: (page) => {
    const p = page as SourcesPage | undefined;
    return { items: (p?.sources ?? []).map((s) => ({ ...s, summary: s.uri,
               kindLabel: s.kind_label })),
             unusable: p?.unusable ?? [] };
  },
};

const nameOf = (field: Field) => field.key.split(".").pop() as string;

const INPUT = "h-[38px] px-3 border border-line-2 rounded-control bg-surface text-[14px] text-ink w-full";
const GHOST = "h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[13px] cursor-pointer disabled:opacity-60";


/** **Settings → Running → Places to run** (#618, board *Runners UI*): this machine and every
 *  configured runner, each with its last check and what it found; one that cannot be used is
 *  listed with why rather than left out. Adding or editing opens a form showing only that kind's
 *  fields, with a multi-line key that stays hidden and a check before saving. */
export function Runners(props: { entry: Entry; onWrite: (value: unknown) => void }) {
  // The kinds a place can be, as Wiener runs them; this machine is always there and set by nobody.
  const kinds = (useWienerKinds().data?.runners ?? []).filter((k) => k.fields.length)
    .map((k) => ({ id: k.kind, label: k.label, says: k.says, fields: k.fields }));
  return <Editor spec={{ ...RUNNERS_SPEC, kinds }} {...props} />;
}

/** **Settings → Running → Cloud data** (#516): the same editor, for sources. */
export function Sources(props: { entry: Entry; onWrite: (value: unknown) => void }) {
  const kinds = (useWienerKinds().data?.sources ?? [])
    .map((k) => ({ id: k.kind, label: k.label, says: k.says, fields: k.fields }));
  return <Editor spec={{ ...SOURCES_SPEC, kinds }} {...props} />;
}

function Editor({ spec, entry, onWrite }: { spec: Spec; entry: Entry; onWrite: (value: unknown) => void }) {
  const client = useQueryClient();
  const fields = (entry.setting.fields ?? []) as unknown as Field[];
  const stored = ((entry.shown.value as Stored[] | null) ?? []).filter((r) => !r.locked);
  const listKey = [spec.queryKey];
  const page = useQuery({ queryKey: listKey, queryFn: () => fromWiener<unknown>(spec.listPath), retry: false });
  const [editing, setEditing] = useState<Stored | "new" | null>(null);
  const [startKind, setStartKind] = useState("");
  const [choosing, setChoosing] = useState(false);
  const begin = (kind = "") => { setStartKind(kind); setChoosing(false); setEditing("new"); };
  const add = () => (spec.addAs === "cards" && spec.kinds.length ? setChoosing(true) : begin());
  const check = useMutation({
    mutationFn: (name: string) => toWiener<Checked>(spec.checkPath(name), {}),
    onSettled: () => void client.invalidateQueries({ queryKey: listKey }),
  });

  /** Every stored record as it is sent back: a secret as `null`, which keeps what is stored. */
  const plain = (record: Stored) => Object.fromEntries(fields.map((f) => {
    const name = nameOf(f);
    return [name, f.kind === "secret" ? null : record[name] ?? null];
  }));
  const save = (record: Stored, replacing?: string) => {
    const others = stored.filter((r) => r.name !== replacing).map(plain);
    onWrite([...others, record]);
    setEditing(null);
    void client.invalidateQueries({ queryKey: listKey });
  };
  const remove = (name: string) => {
    onWrite(stored.filter((r) => r.name !== name).map(plain));
    void client.invalidateQueries({ queryKey: listKey });
  };
  const { items, unusable } = spec.items(page.data);

  if (editing) {
    return <ItemForm spec={spec} fields={fields} initial={editing === "new" ? null : editing} startKind={startKind}
                       taken={stored.map((r) => String(r.name))}
                       onCancel={() => setEditing(null)}
                       onSave={(record) => save(record, editing === "new" ? undefined : String(editing.name))} />;
  }
  return (
    <div className="flex flex-col gap-3 w-full">
      {page.error && <p role="alert" className="m-0 text-[13px] text-needs-you-ink">The run service did not answer, so this list cannot be shown.</p>}
      {!page.isPending && !items.length && !unusable.length && spec.empty && <p className="m-0 text-[13px] text-ink-3">{spec.empty}</p>}
      <ul aria-label={spec.ariaList} className="list-none m-0 p-0 flex flex-col gap-2">
        {items.map((r) => (
          <PlaceCard key={r.name} item={r} checking={check.isPending && check.variables === r.name}
                     onCheck={r.local ? undefined : () => check.mutate(r.name)}
                     onEdit={r.local ? undefined : () => setEditing(stored.find((s) => s.name === r.name) ?? null)}
                     onRemove={r.local ? undefined : () => remove(r.name)} />
        ))}
        {unusable.map((u) => (
          <li key={u.name} aria-label={`${u.name}, cannot be used`}
              className="flex items-center gap-4 flex-wrap px-4 py-3 rounded-panel border border-dashed border-line-2 bg-surface-2">
            <span className="flex-1 min-w-[220px] flex flex-col gap-[3px]">
              <span className="text-[14px] font-semibold text-ink-2">{u.name} <span className="font-medium text-ink-3">· not offered on runs</span></span>
              <span className="text-[12.5px] text-ink-2">{u.why.join("; ")}</span>
            </span>
            {stored.some((s) => s.name === u.name) && (
              <span className="flex gap-[6px]">
                <button type="button" className={`${GHOST} text-ink-2`} aria-label={`Edit ${u.name}`}
                        onClick={() => setEditing(stored.find((s) => s.name === u.name) ?? null)}>Edit</button>
                <button type="button" className={`${GHOST} text-ink-2`} aria-label={`Remove ${u.name}`}
                        onClick={() => remove(u.name)}>Remove</button>
              </span>
            )}
          </li>
        ))}
      </ul>
      {!choosing && (
        <button type="button" onClick={add}
                className="self-start h-[38px] px-4 rounded-button border border-line-2 bg-surface text-ink text-[13.5px] font-semibold cursor-pointer hover:bg-hover">
          {spec.adding}
        </button>
      )}
      {choosing && (
        <div className="settle flex flex-col gap-2">
          <p className="m-0 text-[13px] text-ink-2">Where should runs go?</p>
          <ul aria-label={`Kinds of ${spec.noun}`} className="list-none m-0 p-0 grid gap-2 [grid-template-columns:repeat(auto-fit,minmax(200px,1fr))]">
            {spec.kinds.map((k) => (
              <li key={k.id}>
                <button type="button" aria-label={`Set up ${k.label}`} onClick={() => begin(k.id)}
                        className="lift w-full h-full flex flex-col items-start gap-[4px] px-4 py-3 text-left rounded-panel border border-line bg-surface cursor-pointer hover:border-now">
                  <span className="text-[14px] font-semibold text-ink">{k.label}</span>
                  <span className="text-[12.5px] text-ink-2 leading-[1.5]">{k.says}</span>
                </button>
              </li>
            ))}
          </ul>
          <button type="button" onClick={() => setChoosing(false)}
                  className="self-start border-0 bg-transparent p-0 text-[13px] text-ink-3 cursor-pointer hover:text-ink">Cancel</button>
        </div>
      )}
      {check.error && <p role="alert" className="m-0 text-[13px] text-needs-you-ink">{check.error.message}</p>}
    </div>
  );
}

function PlaceCard({ item: runner, checking, onCheck, onEdit, onRemove }: {
  item: Item; checking: boolean; onCheck?: () => void; onEdit?: () => void; onRemove?: () => void;
}) {
  const problems = runner.problems ?? [];
  const [confirming, setConfirming] = useState(false);
  const status = runner.local ? { text: "Ready", bad: false }
    : !runner.checked_at ? { text: "Not checked yet", bad: false, quiet: true }
    : problems.length ? { text: `${problems.length} ${problems.length === 1 ? "problem" : "problems"}`, bad: true }
    : { text: `Checked ${ago(runner.checked_at)}`, bad: false };
  return (
    <li aria-label={runner.label}
        className={`flex flex-col gap-2 px-4 py-3 rounded-panel border bg-surface ${status.bad ? "border-needs-you-line" : "border-line-soft"}`}>
      <div className="flex items-center gap-4 flex-wrap">
        <span className="flex-1 min-w-[220px] flex flex-col gap-[3px]">
          <span className="text-[14px] font-semibold text-ink">{runner.local ? "This computer" : runner.label}
            {!runner.local && <span className="font-medium text-ink-3"> · {runner.kindLabel}</span>}</span>
          <span className="text-[12.5px] text-ink-3 break-words">{runner.summary}</span>
        </span>
        <span data-testid={`status-${runner.name}`}
              className={`flex items-center gap-[6px] text-[12.5px] font-semibold whitespace-nowrap ${status.bad ? "text-needs-you-ink" : "quiet" in status ? "text-ink-3" : "text-done-ink"}`}>
          <span aria-hidden className={`w-[7px] h-[7px] rounded-full ${status.bad ? "bg-needs-you" : "quiet" in status ? "bg-line-2" : "bg-done"}`} />
          {checking ? "Checking…" : status.text}
        </span>
        {(onCheck || onEdit) && (
          <span className="flex gap-[6px]">
            {onCheck && <button type="button" className={`${GHOST} text-now-ink`} disabled={checking} onClick={onCheck}>
              {problems.length ? "Check again" : "Check"}</button>}
            {onEdit && <button type="button" className={`${GHOST} text-ink-2`} onClick={onEdit}>Edit</button>}
            {onRemove && (confirming
              ? <>
                  <button type="button" className={`${GHOST} text-needs-you-ink border-needs-you-line`} onClick={onRemove}>Remove {runner.label}</button>
                  <button type="button" className={`${GHOST} text-ink-2`} onClick={() => setConfirming(false)}>Keep it</button>
                </>
              : <button type="button" className={`${GHOST} text-ink-2`} aria-label={`Remove ${runner.label}`} onClick={() => setConfirming(true)}>Remove</button>)}
          </span>
        )}
      </div>
      {problems.length > 0 && (
        <ul aria-label={`What the check found on ${runner.label}`}
            className="list-none m-0 px-3 py-2 rounded-control bg-needs-you-soft text-[13px] text-ink flex flex-col gap-1">
          {problems.map((p) => <li key={p}>{p}</li>)}
        </ul>
      )}
    </li>
  );
}

/** Adding or editing one item. A stored secret is shown as set and kept unless replaced. */
function ItemForm({ spec, fields, initial, startKind = "", taken, onCancel, onSave }: {
  spec: Spec; fields: Field[]; initial: Stored | null; startKind?: string; taken: string[];
  onCancel: () => void; onSave: (record: Stored) => void;
}) {
  const byName = Object.fromEntries(fields.map((f) => [nameOf(f), f]));
  // The kind chosen, else the first one served: read each time, so a form opened before the
  // kinds arrive never saves an empty kind.
  const [chosen, setKind] = useState(String(initial?.kind ?? startKind));
  const kind = chosen || spec.kinds[0]?.id || "";
  const [values, setValues] = useState<{ [field: string]: string }>(() => Object.fromEntries(
    fields.filter((f) => f.kind !== "secret").map((f) => [nameOf(f), String(initial?.[nameOf(f)] ?? f.default ?? "")])));
  const [secrets, setSecrets] = useState<{ [field: string]: string }>({});
  const [replacing, setReplacing] = useState<{ [field: string]: boolean }>({});
  const shown = [...spec.common, ...(spec.kinds.find((k) => k.id === kind)?.fields ?? [])];
  const editingName = initial ? String(initial.name) : null;
  const nameTaken = values.name && values.name !== editingName && taken.includes(values.name);

  /** The record as saved: this kind's fields, others left empty, a secret `null` unless typed. */
  const record = (): Stored => Object.fromEntries(fields.map((f) => {
    const name = nameOf(f);
    if (name === "kind") return [name, kind];
    if (!shown.includes(name)) return [name, f.kind === "secret" ? null : null];
    if (f.kind === "secret") return [name, secrets[name] ? secrets[name] : null];
    if (f.kind === "number") return [name, values[name] === "" ? null : Number(values[name])];
    return [name, values[name] === "" ? null : values[name]];
  }));
  const check = useMutation({
    mutationFn: () => toWiener<Checked>(spec.checkUnsavedPath, { record: record() }),
  });

  const control = (name: string) => {
    const f = byName[name];
    if (!f) return null;
    const id = `runner-${name}`;
    const stored = initial?.[name] as Secret | undefined;
    const label = <label htmlFor={id} className="text-[13px] font-semibold text-ink-2">{f.label}</label>;
    const help = <span id={`${id}-help`} className="text-[12px] text-ink-3">{f.description}</span>;
    if (f.kind === "secret" && stored?.set && !replacing[name]) {
      return (
        <div key={name} className={`flex flex-col gap-[6px] ${spec.multiline.has(name) ? "sm:col-span-2" : ""}`}>
          <span className="text-[13px] font-semibold text-ink-2">{f.label}</span>
          <span className="flex items-center gap-3 text-[13px] text-ink-2">{stored.last4 ? `Set, ending ${stored.last4}` : "Set"}
            <button type="button" className="border-0 bg-transparent p-0 text-now-ink font-semibold cursor-pointer"
                    onClick={() => setReplacing({ ...replacing, [name]: true })}>Replace</button></span>
        </div>
      );
    }
    if (f.kind === "choice") {
      return (
        <div key={name} className="flex flex-col gap-[6px]">{label}
          <select id={id} aria-describedby={`${id}-help`} value={values[name]} onChange={(e) => setValues({ ...values, [name]: e.target.value })} className={INPUT}>
            {(f.options ?? []).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>{help}
        </div>
      );
    }
    if (spec.multiline.has(name)) {
      const secret = f.kind === "secret";
      return (
        <div key={name} className="flex flex-col gap-[6px] sm:col-span-2">{label}
          <textarea id={id} aria-describedby={`${id}-help`} rows={secret ? 4 : 2} spellCheck={false} autoComplete="off"
                    value={secret ? secrets[name] ?? "" : values[name]}
                    onChange={(e) => secret ? setSecrets({ ...secrets, [name]: e.target.value }) : setValues({ ...values, [name]: e.target.value })}
                    className={`px-3 py-2 border border-line-2 rounded-control bg-surface font-data text-[12.5px] text-ink resize-y ${secret ? "[-webkit-text-security:disc]" : ""}`} />
          {help}
        </div>
      );
    }
    return (
      <div key={name} className="flex flex-col gap-[6px]">{label}
        <input id={id} aria-describedby={`${id}-help`} type={f.kind === "secret" ? "password" : f.kind === "number" ? "number" : "text"} autoComplete="off"
               value={f.kind === "secret" ? secrets[name] ?? "" : values[name]}
               // A saved item's name is its key, fixed once made: its label is the rename.
               readOnly={name === "name" && !!initial}
               onChange={(e) => f.kind === "secret" ? setSecrets({ ...secrets, [name]: e.target.value }) : setValues({ ...values, [name]: e.target.value })}
               className={`${INPUT} read-only:text-ink-3 read-only:bg-surface-2`} />{help}
      </div>
    );
  };

  return (
    <section aria-label={initial ? `Edit ${editingName}` : spec.adding}
             className="w-full flex flex-col gap-5 p-5 rounded-panel border border-line bg-surface">
      <header className="flex flex-col gap-1">
        <h3 className="m-0 text-[17px] font-semibold text-ink">{initial ? `Edit ${String(initial.label || editingName)}` : spec.adding}</h3>
        <p className="m-0 text-[13px] text-ink-2 leading-[1.5]">Keys are stored sealed and shown only by their last four characters.</p>
      </header>
      <fieldset className="m-0 p-0 border-0 flex flex-col gap-2">
        <legend className="mb-2 text-[13px] font-semibold text-ink-2">Kind</legend>
        <div className="grid gap-[10px] sm:grid-cols-3">
          {spec.kinds.map((k) => (
            <button key={k.id} type="button" aria-pressed={k.id === kind} onClick={() => { setKind(k.id); check.reset(); }}
                    className={`flex flex-col items-start gap-1 px-[14px] py-3 rounded-panel text-left cursor-pointer ${k.id === kind ? "border-2 border-action bg-now-soft" : "border border-line-2 bg-surface m-[1px]"}`}>
              <span className="text-[14px] font-semibold text-ink">{k.label}</span>
              <span className="text-[12.5px] text-ink-3">{k.says}</span>
            </button>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-x-4 gap-y-[14px] sm:grid-cols-2">
        {shown.map(control)}
      </div>
      {nameTaken && <p role="alert" className="m-0 text-[13px] text-needs-you-ink">Another {spec.noun} is already called {values.name}.</p>}
      <section aria-label="Check" className="border-t border-line-soft pt-4 flex flex-col gap-[10px]">
        <div className="flex items-center gap-3 flex-wrap">
          <button type="button" onClick={() => check.mutate()} disabled={check.isPending || !values.name}
                  className="h-[36px] px-[14px] rounded-control border border-now-line bg-now-soft text-[13.5px] font-semibold text-now-ink cursor-pointer disabled:opacity-60">
            {check.isPending ? "Checking…" : "Check before saving"}
          </button>
          <span className="text-[12.5px] text-ink-3">
            {check.data ? `Checked just now. You can save with a problem; this ${spec.noun} is not offered until it is fixed.`
              : "Connects with these settings and checks what a run needs. Nothing is saved yet."}
          </span>
        </div>
        {check.data && (
          <ul aria-label="What the check found" className="list-none m-0 p-0 flex flex-col gap-[6px] text-[13.5px]">
            {check.data.ok
              ? <li className="flex items-center gap-[10px]"><span aria-hidden className="w-2 h-2 rounded-full bg-done" />Everything it needs is there.</li>
              : check.data.problems.map((p) => (
                  <li key={p} className="flex items-center gap-[10px]"><span aria-hidden className="w-2 h-2 rounded-full bg-needs-you shrink-0" />{p}</li>
                ))}
          </ul>
        )}
        {check.error && <p role="alert" className="m-0 text-[13px] text-needs-you-ink">{check.error.message}</p>}
      </section>
      <footer className="flex justify-end gap-[10px] flex-wrap">
        <button type="button" onClick={onCancel} className="h-[40px] px-4 rounded-button border border-line-2 bg-surface text-[14px] text-ink-2 cursor-pointer">Cancel</button>
        <button type="button" disabled={!values.name || !!nameTaken} onClick={() => onSave(record())}
                className="h-[40px] px-[18px] rounded-button border-0 bg-action text-on-action shadow-raise text-[14px] font-semibold cursor-pointer disabled:opacity-60">
          Save this {spec.noun}
        </button>
      </footer>
    </section>
  );
}
