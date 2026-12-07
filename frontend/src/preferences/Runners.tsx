import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { get as fromWiener, post as toWiener } from "../wiener/api/client";
import type { components as wiener } from "../wiener/api/schema";
import type { Entry } from "./usePreferences";

type RunnersPage = wiener["schemas"]["RunnersPage"];
type SourcesPage = wiener["schemas"]["SourcesPage"];
type Checked = wiener["schemas"]["Checked"];

/** One row of the list, whatever the collection: a runner or a cloud data source. */
type Item = { name: string; label: string; kind: string; summary: string; local?: boolean;
              checked_at?: string | null; problems: string[] };

/** **What differs between the collections one editor serves** (#618, #516): the words, the kinds
 *  and their fields, and where the list and its checks are. Everything else is the same editor. */
export type Spec = {
  noun: string; adding: string; intro: string; empty: string; ariaList: string;
  kinds: { id: string; label: string; says: string; fields: string[] }[];
  common: string[]; multiline: Set<string>; kindLabel: Record<string, string>;
  listPath: string; queryKey: string; checkPath: (name: string) => string; checkUnsavedPath: string;
  items: (page: unknown) => { items: Item[]; unusable: { name: string; why: string[] }[] };
};
type Field = { key: string; label: string; help: string; kind: string; default?: unknown;
               options?: { value: string; label: string }[] };
type Stored = { [field: string]: unknown };
type Secret = { set?: boolean; last4?: string | null };

/** Which of `running.runners`' fields each kind of place uses (#618). The record is one shape for
 *  every kind, and each kind's config takes only its own fields, so the form shows only those.
 *  `Runners.test.tsx` holds that every declared field belongs to a kind or to all of them. */
export const COMMON = ["name", "label"];
export const KINDS: Spec["kinds"] = [
  { id: "awsbatch", label: "AWS Batch", says: "Steps on Batch; files via S3",
    fields: ["region", "queue", "bucket", "prefix", "cli_path", "access_key_id", "secret_access_key"] },
  { id: "azurebatch", label: "Azure Batch", says: "Steps on Batch pools; files via Blob",
    fields: ["location", "container", "batch_account", "batch_account_key", "storage_account",
             "storage_account_key", "prefix"] },
  { id: "ssh", label: "Cluster over SSH", says: "Slurm, PBS, LSF, SGE, or one server",
    fields: ["host", "port", "user", "host_key", "private_key", "remote_root", "scheduler", "queue",
             "shared_here", "shared_there"] },
];
const KIND_LABEL: { [kind: string]: string } = { local: "This machine", awsbatch: "AWS Batch",
  azurebatch: "Azure Batch", ssh: "Cluster over SSH" };

export const RUNNERS_SPEC: Spec = {
  noun: "place to run", adding: "Add a place to run", ariaList: "Places to run",
  intro: "This machine is always there. Add AWS Batch, Azure Batch or a cluster over SSH: results come back here, and the files a run uses are copied for that run only.",
  empty: "",
  kinds: KINDS, common: COMMON, multiline: new Set(["host_key", "private_key"]), kindLabel: KIND_LABEL,
  listPath: "/api/wiener/runners", queryKey: "runners", checkPath: (n) => `/api/wiener/runners/${encodeURIComponent(n)}/check`,
  checkUnsavedPath: "/api/wiener/runners/check",
  items: (page) => {
    const p = page as RunnersPage | undefined;
    return { items: (p?.runners ?? []).map((r) => ({ ...r, local: r.kind === "local",
               summary: `${r.summary}${r.destination ? ` · copies to ${r.destination}` : ""}` })),
             unusable: p?.unusable ?? [] };
  },
};

/** `running.sources` (#516): buckets and containers a lab's data already sits in, read in place. */
export const SOURCE_KINDS: Spec["kinds"] = [
  { id: "s3", label: "Amazon S3", says: "A bucket, read with a key that can list and read it",
    fields: ["region", "bucket", "prefix", "access_key_id", "secret_access_key"] },
  { id: "azure", label: "Azure Blob", says: "A container, read with its storage account key",
    fields: ["storage_account", "storage_account_key", "container", "prefix"] },
];

export const SOURCES_SPEC: Spec = {
  noun: "cloud source", adding: "Add cloud data", ariaList: "Cloud data",
  intro: "A bucket or container your data already sits in. Data lists its folders and measures each file's first 4 MB; runs read the files where they are. Comeni only reads it.",
  empty: "No cloud data yet.",
  kinds: SOURCE_KINDS, common: COMMON, multiline: new Set(), kindLabel: { s3: "Amazon S3", azure: "Azure Blob" },
  listPath: "/api/wiener/sources", queryKey: "sources", checkPath: (n) => `/api/wiener/sources/${encodeURIComponent(n)}/check`,
  checkUnsavedPath: "/api/wiener/sources/check",
  items: (page) => {
    const p = page as SourcesPage | undefined;
    return { items: (p?.sources ?? []).map((s) => ({ ...s, summary: s.uri })), unusable: p?.unusable ?? [] };
  },
};

const nameOf = (field: Field) => field.key.split(".").pop() as string;
/** A field's help without the "AWS:" kind prefix the shared record needs in other menus. */
const helpOf = (field: Field) => field.help.replace(/^(AWS|Azure|SSH): /, "");

const INPUT = "h-[38px] px-3 border border-line-2 rounded-control bg-surface text-[14px] text-ink w-full";
const GHOST = "h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[13px] cursor-pointer disabled:opacity-60";

export function ago(iso: string, now = Date.now()): string {
  const minutes = Math.max(0, Math.round((now - new Date(iso).getTime()) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} ${minutes === 1 ? "minute" : "minutes"} ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} ${hours === 1 ? "hour" : "hours"} ago`;
  return `${Math.round(hours / 24)} days ago`;
}

/** **Settings → Running → Places to run** (#618, board *Runners UI*): this machine and every
 *  configured runner, each with its last check and what it found; one that cannot be used is
 *  listed with why rather than left out. Adding or editing opens a form showing only that kind's
 *  fields, with a multi-line key that stays hidden and a check before saving. */
export function Runners(props: { entry: Entry; onWrite: (value: unknown) => void }) {
  return <Editor spec={RUNNERS_SPEC} {...props} />;
}

/** **Settings → Running → Cloud data** (#516): the same editor, for sources. */
export function Sources(props: { entry: Entry; onWrite: (value: unknown) => void }) {
  return <Editor spec={SOURCES_SPEC} {...props} />;
}

function Editor({ spec, entry, onWrite }: { spec: Spec; entry: Entry; onWrite: (value: unknown) => void }) {
  const client = useQueryClient();
  const fields = (entry.setting.fields ?? []) as unknown as Field[];
  const stored = ((entry.shown.value as Stored[] | null) ?? []).filter((r) => !r.locked);
  const listKey = [spec.queryKey];
  const page = useQuery({ queryKey: listKey, queryFn: () => fromWiener<unknown>(spec.listPath), retry: false });
  const [editing, setEditing] = useState<Stored | "new" | null>(null);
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
    return <ItemForm spec={spec} fields={fields} initial={editing === "new" ? null : editing}
                       taken={stored.map((r) => String(r.name))}
                       onCancel={() => setEditing(null)}
                       onSave={(record) => save(record, editing === "new" ? undefined : String(editing.name))} />;
  }
  return (
    <div className="flex flex-col gap-3 w-full">
      <div className="flex items-start gap-4 flex-wrap">
        <p className="m-0 flex-1 min-w-[240px] text-[13px] text-ink-3 leading-[1.5]">{spec.intro}</p>
        <button type="button" onClick={() => setEditing("new")}
                className="h-[40px] px-4 rounded-button border-0 bg-action text-on-action shadow-raise text-[14px] font-semibold cursor-pointer">
          {spec.adding}
        </button>
      </div>
      {page.error && <p role="alert" className="m-0 text-[13px] text-needs-you-ink">The run service did not answer, so this list cannot be shown.</p>}
      {!page.isPending && !items.length && !unusable.length && spec.empty && <p className="m-0 text-[13px] text-ink-3">{spec.empty}</p>}
      <ul aria-label={spec.ariaList} className="list-none m-0 p-0 flex flex-col gap-2">
        {items.map((r) => (
          <PlaceCard key={r.name} item={r} kindLabel={spec.kindLabel} checking={check.isPending && check.variables === r.name}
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
              <button type="button" className={`${GHOST} text-now-ink`}
                      onClick={() => setEditing(stored.find((s) => s.name === u.name) ?? null)}>Fix it</button>
            )}
          </li>
        ))}
      </ul>
      {check.error && <p role="alert" className="m-0 text-[13px] text-needs-you-ink">{check.error.message}</p>}
    </div>
  );
}

function PlaceCard({ item: runner, kindLabel, checking, onCheck, onEdit, onRemove }: {
  item: Item; kindLabel: Record<string, string>; checking: boolean; onCheck?: () => void; onEdit?: () => void; onRemove?: () => void;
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
          <span className="text-[14px] font-semibold text-ink">{runner.local ? "This machine" : runner.label}
            {!runner.local && <span className="font-medium text-ink-3"> · {kindLabel[runner.kind] ?? runner.kind}</span>}</span>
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
function ItemForm({ spec, fields, initial, taken, onCancel, onSave }: {
  spec: Spec; fields: Field[]; initial: Stored | null; taken: string[];
  onCancel: () => void; onSave: (record: Stored) => void;
}) {
  const byName = Object.fromEntries(fields.map((f) => [nameOf(f), f]));
  const [kind, setKind] = useState(String(initial?.kind ?? spec.kinds[0].id));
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
    const help = <span id={`${id}-help`} className="text-[12px] text-ink-3">{helpOf(f)}</span>;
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
               onChange={(e) => f.kind === "secret" ? setSecrets({ ...secrets, [name]: e.target.value }) : setValues({ ...values, [name]: e.target.value })}
               className={INPUT} />{help}
      </div>
    );
  };

  return (
    <section aria-label={initial ? `Edit ${editingName}` : spec.adding}
             className="w-full flex flex-col gap-5 p-5 rounded-panel border border-line bg-surface">
      <header className="flex flex-col gap-1">
        <h3 className="m-0 text-[17px] font-semibold text-ink">{initial ? `Edit ${String(initial.label || editingName)}` : spec.adding}</h3>
        <p className="m-0 text-[13px] text-ink-2 leading-[1.5]">{spec.intro} Keys are stored sealed.</p>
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
