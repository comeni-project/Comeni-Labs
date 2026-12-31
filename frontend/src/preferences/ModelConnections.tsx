import { useMutation, useQueries, useQuery } from "@tanstack/react-query";

import { post } from "../api/client";
import { useState } from "react";

import { ConnectionSetup, type SetupResult } from "./ConnectionSetup";
import { Badge } from "./parts";
import { useKinds } from "../kinds";
import { primaryButton, providerOf, secondaryButton, type Connection, type Provider } from "./providers";
import { listModels } from "./useAction";
import { useWrite, type Entry, type Menu } from "./usePreferences";

/** Guided setup over the same sealed collection used by the settings API. */
export function ModelConnections({ entry, menu }: { entry: Entry; menu?: Menu }) {
  const records = (entry.shown.value as Connection[] | null) ?? [];
  const [editing, setEditing] = useState<Connection | "new" | null>(null);
  const [preset, setPreset] = useState<{ provider: Provider; endpoint: string } | undefined>(undefined);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [savedName, setSavedName] = useState<string | null>(null);
  const write = useWrite();
  const defaultModel = menu?.sections.flatMap((s) => s.entries).find((e) => e.setting.key === "models.default");
  const current = (defaultModel?.shown.value ?? null) as { connection: string; model: string } | null;
  const makeDefault = (connection: string, model: string) =>
    write.mutateAsync({ key: "models.default", served: "mendel", value: { connection, model } });
  const providers = useKinds().data?.providers ?? [];
  const found = useFound(providers.filter((p) => p.detects && !records.some((r) => providerOf(providers, r)?.id === p.id)));
  // A connection saved without a provider is a custom server's, whatever Mendel calls that one.
  const customId = useKinds().data?.providers.find((p) => p.custom)?.id ?? "";
  const fields = entry.setting.fields.map((f) => f.key.split(".").pop()!);
  const serialise = (record: Connection) => Object.fromEntries(fields.map((field) => [field,
    field === "key" ? typeof record.key === "string" ? record.key : null : record[field as keyof Connection] ?? (field === "provider" ? customId : ""),
  ]));
  const replace = async (next: Connection[]) => write.mutateAsync({ key: entry.setting.key,
    value: next.filter((r) => !r.locked).map(serialise), served: "mendel" });
  const save = async ({ connection, model, useDefault }: SetupResult) => {
    setSaving(true); setError(null); setSaved(null);
    let connectionSaved = false;
    try {
      await replace([...records.filter((r) => r.name !== connection.name), connection]);
      connectionSaved = true; setSavedName(connection.name);
      if (useDefault && model) await write.mutateAsync({ key: "models.default", served: "mendel",
        value: { connection: connection.name, model } });
      setEditing(null); setSaved(`${connection.name} saved${useDefault && model ? " and set as the default" : ""}.`);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "Could not save the connection. Try again.";
      setError(connectionSaved ? `Connection saved, but the default model could not be changed. Retry Finish setup. ${message}` : message);
    }
    finally { setSaving(false); }
  };
  const open = (value: Connection | "new", from?: { provider: Provider; endpoint: string }) => {
    setEditing(value); setPreset(from); setError(null); setSaved(null); setSavedName(null);
  };

  return (
    <div className="flex flex-col gap-4">
      {!editing && found.map(({ provider, server }) => (
        <div key={provider.id} className="flex flex-wrap items-center gap-3 rounded-control border border-dashed border-line-2 px-4 py-3">
          <span className="provider-monogram" aria-hidden>{provider.mark}</span>
          <div className="flex-1 min-w-0">
            <p className="m-0 text-body text-ink">Found on this computer: {provider.label}</p>
            <p className="m-0 text-secondary text-ink-3">{server.endpoint} · {server.models.length} {server.models.length === 1 ? "model" : "models"}</p>
          </div>
          <button type="button" aria-label={`Add ${provider.label}`} disabled={entry.shown.locked}
                  onClick={() => open("new", { provider, endpoint: server.endpoint })}
                  className={secondaryButton}>Add</button>
        </div>
      ))}
      {!records.length && !editing && <div className="connection-empty">
        <span className="provider-monogram" aria-hidden>↗</span>
        <div><h3 className="m-0 text-body font-semibold">Choose how Comeni connects</h3>
          <p className="mt-1 mb-0 text-secondary text-ink-3">Local models, API keys, or your ChatGPT subscription.</p></div>
        <button type="button" onClick={() => open("new")} disabled={entry.shown.locked}
          className={primaryButton}>Add connection</button>
      </div>}
      {records.map((record) => <ConnectionCard key={record.name} record={record} disabled={saving || entry.shown.locked}
        current={current} canMakeDefault={!!defaultModel && !defaultModel.shown.locked} onMakeDefault={makeDefault}
        onEdit={() => open(record)} onRemove={async () => {
          setError(null); setSaved(null); setSaving(true);
          try { await replace(records.filter((r) => r.name !== record.name)); }
          catch (cause) { setError(cause instanceof Error ? cause.message : "Could not remove this connection."); }
          finally { setSaving(false); }
        }} />)}
      {records.length > 0 && !editing && <button type="button" disabled={entry.shown.locked} onClick={() => open("new")}
        className={`${secondaryButton} self-start`}>Add connection</button>}
      {editing && <ConnectionSetup key={typeof editing === "string" ? `new-${preset?.provider.id ?? ""}` : editing.name}
        initial={typeof editing === "string" ? undefined : editing} preset={preset} names={records.map((r) => r.name).filter((n) => n !== savedName)}
        defaultAllowed={!!defaultModel && !defaultModel.shown.locked}
        suggestDefault={!!defaultModel && !defaultModel.shown.locked && !defaultModel.shown.value && editing === "new"}
        pending={saving} error={error} onSave={save} onCancel={() => { setEditing(null); setError(null); }} />}
      {!editing && error && <p role="alert" className="m-0 text-secondary text-needs-you-ink">{error}</p>}
      {saved && <p role="status" className="m-0 text-secondary text-done-ink">{saved}</p>}
    </div>
  );
}

/** Local model servers running here that no connection uses yet, looked for once per provider. */
function useFound(detectable: Provider[]) {
  const answers = useQueries({ queries: detectable.map((provider) => ({
    queryKey: ["models", "detect", provider.id],
    queryFn: () => post<{ endpoint: string; models: string[] }[]>("/settings/models/detect", { provider: provider.id }),
    retry: false, staleTime: 60_000,
  })) });
  return detectable.flatMap((provider, i) => {
    const server = answers[i]?.data?.[0];
    return server ? [{ provider: provider as Provider, server }] : [];
  });
}

/** A model id as a person reads it: without the dialect prefix the server needs (`ollama_chat/`). */
const named = (model: string) => model.includes("/") ? model.slice(model.indexOf("/") + 1) : model;
const SHOWN_MODELS = 6;

function ConnectionCard({ record, disabled, current, canMakeDefault, onMakeDefault, onEdit, onRemove }: {
  record: Connection; disabled: boolean; current: { connection: string; model: string } | null; canMakeDefault: boolean;
  onMakeDefault: (connection: string, model: string) => Promise<unknown>; onEdit: () => void; onRemove: () => Promise<void>;
}) {
  const models = useQuery({ queryKey: ["models", "list", record.name], queryFn: () => listModels("models.connections", record.name),
                            retry: false, staleTime: 60_000 });
  const [all, setAll] = useState(false);
  const listed = models.data?.ok ? (models.data.values as string[] | undefined) ?? [] : [];
  const provider = providerOf(useKinds().data?.providers ?? [], record);
  const [confirm, setConfirm] = useState(false);
  const check = useMutation({ mutationFn: () => listModels("models.connections", record.name) });
  const key = typeof record.key === "object" ? record.key : null;
  return (
    <div className="connection-record">
      <div className="flex flex-wrap items-center gap-3">
        <span className="provider-monogram" aria-hidden>{provider?.mark}</span>
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2"><strong className="text-body">{record.name}</strong>
            {record.locked && <Badge>Fixed at setup</Badge>}</div>
          <p className="m-0 text-secondary text-ink-3 break-all">{record.provider && !provider?.custom ? provider?.label : record.server === "hosted" ? "Hosted provider" : provider?.label}
            {record.endpoint ? ` · ${record.endpoint}` : ""}{key?.set ? ` · key ending ${key.last4 ?? "••••"}` : ""}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => check.mutate()} disabled={check.isPending || disabled} className={secondaryButton}>{check.isPending ? "Checking…" : "Check connection"}</button>
          {!record.locked && <><button type="button" onClick={onEdit} disabled={disabled} className={secondaryButton}>Edit</button>
            <button type="button" onClick={() => setConfirm(!confirm)} disabled={disabled} className={secondaryButton}>Remove</button></>}
        </div>
      </div>
      {listed.length > 0 && (
        <ul aria-label={`Models on ${record.name}`} className="list-none m-0 mt-3 p-0 flex flex-col">
          {(all ? listed : listed.slice(0, SHOWN_MODELS)).map((model) => {
            const isDefault = current?.connection === record.name && current.model === model;
            return (
              <li key={model} className="flex items-center gap-3 py-[7px] border-t border-line-soft first:border-t-0 text-secondary">
                <span className="flex-1 min-w-0 truncate font-data text-ink">{named(model)}</span>
                {isDefault ? <span className="text-now-ink font-semibold">Default</span>
                  : canMakeDefault && (
                    <button type="button" disabled={disabled} aria-label={`Make ${named(model)} the default`}
                            onClick={() => void onMakeDefault(record.name, model)}
                            className="border-0 bg-transparent p-0 text-ink-3 cursor-pointer hover:text-ink">Make default</button>
                  )}
              </li>
            );
          })}
          {!all && listed.length > SHOWN_MODELS && (
            <li><button type="button" onClick={() => setAll(true)} className="border-0 bg-transparent p-0 py-[7px] text-secondary text-now-ink cursor-pointer">
              Show all {listed.length} models</button></li>
          )}
        </ul>
      )}
      {models.data && models.data.ok === false && <p className="mt-3 mb-0 text-secondary text-needs-you-ink">{models.data.says}</p>}
      {check.data && <p role="status" className={`mt-3 mb-0 text-secondary ${check.data.ok === false ? "text-needs-you-ink" : "text-ink-2"}`}>{check.data.says}</p>}
      {check.error && <p role="alert" className="mt-3 mb-0 text-secondary text-needs-you-ink">Could not check this connection. Try again.</p>}
      {confirm && <div className="mt-3 flex flex-wrap items-center gap-3 text-secondary text-ink-2">
        <span>Remove {record.name}? Any model choices using it will need another connection.</span>
        <button type="button" disabled={disabled} className={secondaryButton} onClick={async () => {
          try { await onRemove(); } finally { setConfirm(false); }
        }}>{disabled ? "Removing…" : "Remove connection"}</button>
        <button type="button" onClick={() => setConfirm(false)} className={secondaryButton}>Keep connection</button>
      </div>}
    </div>
  );
}
