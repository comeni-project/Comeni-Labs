import type { ProviderView } from "../kinds";

/** A provider a person can connect, as Mendel serves it (`useKinds`). Model names always come from
 *  discovery or an explicit choice. */
export type Provider = ProviderView;
export type Connection = { name: string; provider?: string; server?: string; endpoint?: string;
  key?: { set: boolean; last4: string | null } | string | null; locked?: boolean };

/** The provider a stored connection was made with: by its id, else by its address, else the
 *  custom server that speaks what it says. `undefined` until the providers are served. */
export function providerOf(providers: Provider[], connection: Connection): Provider | undefined {
  return providers.find((p) => p.id === connection.provider)
    ?? providers.find((p) => p.endpoint && p.endpoint === connection.endpoint)
    // A server that speaks Ollama's own protocol is Ollama's preset; anything else, a custom one.
    ?? (connection.server === "ollama" ? providers.find((p) => !p.custom && p.server === "ollama") : undefined)
    ?? providers.find((p) => p.custom);
}

export const setupField = "connection-field";
export const secondaryButton = "connection-button";
export const primaryButton = "connection-button connection-primary";

/** A model id as a person reads it: without the dialect prefix the server needs to call it
 *  (`ollama_chat/qwen3:8b` is *qwen3:8b*). The one place a model is named for show. */
export const modelName = (model: string) => (model.includes("/") ? model.slice(model.indexOf("/") + 1) : model);

