import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { ModelConnections } from "./ModelConnections";
import type { Entry, Menu } from "./usePreferences";

const entry = { setting: { key: "models.connections", fields: ["provider", "name", "server", "endpoint", "key"].map((key) => ({ key: `connection.${key}` })) }, shown: { value: [], locked: false } } as unknown as Entry;
const menu = { sections: [{ entries: [{ setting: { key: "models.default" }, shown: { value: null, locked: false } }] }] } as unknown as Menu;
afterEach(() => vi.unstubAllGlobals());

it("saves the connection before assigning the default model", async () => {
  const writes: { key: string; value: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    if (init.method === "PUT") writes.push({ key: url, value: JSON.parse(String(init.body)).value });
    return { ok: true, status: 200, json: async () => url.endsWith("/detect")
      ? [{ endpoint: "http://ollama:11434", models: ["ollama_chat/local"] }] : {} };
  }));
  render(<QueryClientProvider client={new QueryClient()}><ModelConnections entry={entry} menu={menu} /></QueryClientProvider>);
  await userEvent.click(screen.getByRole("button", { name: "Add connection" }));
  await userEvent.click(screen.getByRole("button", { name: /Ollama Models on/ }));
  await userEvent.click(await screen.findByRole("button", { name: "local" }));
  await userEvent.click(screen.getByRole("button", { name: "Finish setup" }));
  await screen.findByText("Ollama saved and set as the default.");
  expect(writes).toEqual([
    { key: "/api/settings/models.connections", value: [{ provider: "ollama", name: "Ollama", server: "ollama", endpoint: "http://ollama:11434", key: null }] },
    { key: "/api/settings/models.default", value: { connection: "Ollama", model: "ollama_chat/local" } },
  ]);
});

it("removes only the chosen record and retains masked keys without storing environment records", async () => {
  const fetch = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({}) });
  vi.stubGlobal("fetch", fetch);
  const populated = { ...entry, shown: { ...entry.shown, value: [
    { name: "From .env", provider: "custom", server: "ollama", endpoint: "http://env", locked: true },
    { name: "Keep", provider: "openai", server: "hosted", endpoint: "https://api.openai.com/v1", key: { set: true, last4: "1234" } },
    { name: "Remove", provider: "ollama", server: "ollama", endpoint: "http://ollama:11434" },
  ] } } as unknown as Entry;
  render(<QueryClientProvider client={new QueryClient()}><ModelConnections entry={populated} menu={menu} /></QueryClientProvider>);
  await userEvent.click(screen.getAllByRole("button", { name: "Remove" })[1]);
  await userEvent.click(screen.getByRole("button", { name: "Remove connection" }));
  await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/settings/models.connections", expect.objectContaining({
    method: "PUT", body: JSON.stringify({ value: [{ provider: "openai", name: "Keep", server: "hosted", endpoint: "https://api.openai.com/v1", key: null }] }),
  })));
});

it("reuses an existing subscription sign-in and offers clickable account models", async () => {
  const writes: { key: string; value: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "PUT") writes.push({ key: url, value: JSON.parse(String(init.body)).value });
    const body = url.endsWith("/chatgpt") ? { signed_in: true }
      : url.endsWith("/chatgpt/models") ? { ok: true, says: "Found models", values: ["chatgpt/plan-model"] } : {};
    return { ok: true, status: 200, json: async () => body };
  }));
  render(<QueryClientProvider client={new QueryClient()}><ModelConnections entry={entry} menu={menu} /></QueryClientProvider>);
  await userEvent.click(screen.getByRole("button", { name: "Add connection" }));
  await userEvent.click(screen.getByRole("button", { name: /ChatGPT subscription Use/ }));
  await userEvent.click(await screen.findByRole("button", { name: "plan-model" }));
  await userEvent.click(screen.getByRole("button", { name: "Finish setup" }));
  await screen.findByText("ChatGPT subscription saved and set as the default.");
  expect(writes[0].value).toEqual([{ provider: "chatgpt", name: "ChatGPT subscription", server: "hosted", endpoint: "", key: null }]);
  // No temperature: the server fixes what a ChatGPT model accepts (`ChatGptDialect.fixed`).
  expect(writes[1].value).toEqual({ connection: "ChatGPT subscription", model: "chatgpt/plan-model" });
});

const OLLAMA = { id: "ollama", label: "Ollama", category: "local", mark: "O", server: "ollama", endpoint: "http://ollama:11434",
                 detail: "Models on this computer", docs: "", key_url: "", prefix: "ollama_chat/", probed: true, detects: true, custom: false };

it("lists each connection's models, marks the default, and makes another one the default (issue 698)", async () => {
  const writes: { key: string; value: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "PUT") writes.push({ key: url, value: JSON.parse(String(init.body)).value });
    const body = url.endsWith("/items/Local/models") ? { ok: true, says: "Found 2 models.", values: ["ollama_chat/qwen3:8b", "ollama_chat/llama3.1:8b"] }
      : url.endsWith("/kinds") ? { providers: [OLLAMA] } : {};
    return { ok: true, status: 200, json: async () => body };
  }));
  const local = { ...entry, shown: { ...entry.shown, value: [{ name: "Local", provider: "ollama", server: "ollama", endpoint: "http://ollama:11434" }] } } as unknown as Entry;
  const withDefault = { sections: [{ entries: [{ setting: { key: "models.default" }, shown: { value: { connection: "Local", model: "ollama_chat/qwen3:8b" }, locked: false } }] }] } as unknown as Menu;
  render(<QueryClientProvider client={new QueryClient()}><ModelConnections entry={local} menu={withDefault} /></QueryClientProvider>);
  expect(await screen.findByText("qwen3:8b")).toBeTruthy();
  expect(screen.getByText("Default")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Make llama3.1:8b the default" }));
  await waitFor(() => expect(writes).toEqual([{ key: "/api/settings/models.default", value: { connection: "Local", model: "ollama_chat/llama3.1:8b" } }]));
});

it("offers a local model server that is running here but not added yet", async () => {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const asked = init?.body ? JSON.parse(String(init.body)).provider : null;
    const body = url.endsWith("/kinds") ? { providers: [OLLAMA] }
      : url.endsWith("/detect") ? (asked === "ollama" ? [{ endpoint: "http://ollama:11434", models: ["ollama_chat/qwen3:8b", "ollama_chat/phi4"] }] : []) : {};
    return { ok: true, status: 200, json: async () => body };
  }));
  render(<QueryClientProvider client={new QueryClient()}><ModelConnections entry={entry} menu={menu} /></QueryClientProvider>);
  expect(await screen.findByText(/Found on this computer: Ollama/)).toBeTruthy();
  expect(screen.getAllByText(/2 models/).map((el) => el.textContent)).toEqual(["http://ollama:11434 · 2 models"]);
  await userEvent.click(screen.getByRole("button", { name: "Add Ollama" }));
  const setup = await screen.findByRole("region", { name: "Add model connection" });
  expect(setup.textContent).toContain("Connect to Ollama");
  expect((screen.getByLabelText("Server address") as HTMLInputElement).value).toBe("http://ollama:11434");
});
