import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ModelPicker } from "./ModelPicker";
import type { Entry, Menu } from "./usePreferences";

const HELP = "Phrases the questions the build asks you and reads your replies.";
const MENU = {
  sections: [{ key: "models", title: "Models", order: 3, served_by: "mendel", entries: [{
    setting: { key: "models.connections", kind: "collection", label: "Connections", description: HELP },
    shown: { value: [{ name: "Local", server: "ollama", endpoint: "http://o:11434", key: { set: false, last4: null } }],
             source: "installation", locked: false, reason: null },
  }] }],
} as unknown as Menu;
const ENTRY = {
  setting: { key: "models.talk", label: "Talking with you", description: HELP, kind: "model", of: "models.connections", default: null },
  shown: { value: null, source: "default", locked: false, reason: null },
} as unknown as Entry;

afterEach(() => vi.unstubAllGlobals());

describe("the model picker", () => {
  it("offers the default and every listed model, and writes a choice", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true, status: 200,
      json: async () => ({ ok: true, says: "2 models", values: ["ollama_chat/gemma3:4b", "ollama_chat/qwen2.5:7b"] }),
    }));
    const onWrite = vi.fn();
    render(<QueryClientProvider client={new QueryClient()}>
      <ModelPicker entry={ENTRY} menu={MENU} onWrite={onWrite} />
    </QueryClientProvider>);
    await userEvent.click(screen.getByRole("button", { name: "Talking with you" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "gemma3:4b Local" })).toBeTruthy());
    expect(screen.getByRole("button", { name: "Same as the default" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "gemma3:4b Local" }));
    expect(onWrite).toHaveBeenCalledWith({ connection: "Local", model: "ollama_chat/gemma3:4b" });
  });

  it("says which connection could not be listed, and still offers Other", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => ({}) }));
    render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ModelPicker entry={ENTRY} menu={MENU} onWrite={vi.fn()} />
    </QueryClientProvider>);
    expect(await screen.findByText("Could not list models on Local.")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Talking with you" }));
    expect(screen.getByRole("button", { name: "Enter a model ID…" })).toBeTruthy();
  });

  it("says what the server said when a connection could not list its models", async () => {
    // Review M4, re-graded: an `ok: false` answer is not an error to the query, so say it here.
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true, status: 200, json: async () => ({ ok: false, says: "Could not list models at http://o:11434 (ConnectError).", values: [] }),
    }));
    render(<QueryClientProvider client={new QueryClient()}>
      <ModelPicker entry={ENTRY} menu={MENU} onWrite={vi.fn()} />
    </QueryClientProvider>);
    expect(await screen.findByText("Could not list models on Local.")).toBeTruthy();
  });
});

it("shows Off for an optional model purpose that does not inherit the default", async () => {
  const entry = { ...ENTRY, setting: { ...ENTRY.setting, inherit_default: false } };
  const menu = { ...MENU, sections: [] };
  render(<QueryClientProvider client={new QueryClient()}>
    <ModelPicker entry={entry} menu={menu} onWrite={vi.fn()} />
  </QueryClientProvider>);
  await userEvent.click(screen.getByRole("button", { name: "Talking with you" }));
  expect(screen.getByRole("button", { name: "Off" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Same as the default" })).toBeNull();
});

describe("a chosen model's call settings (issue 457)", () => {
  const chosen = { ...ENTRY, shown: { ...ENTRY.shown, source: "installation",
    value: { connection: "Local", model: "chatgpt/gpt-6.1-sol" } } } as unknown as Entry;

  it("writes a temperature, reasoning effort and timeout with the choice", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ ok: true, says: "", values: [] }) }));
    const onWrite = vi.fn();
    render(<QueryClientProvider client={new QueryClient()}>
      <ModelPicker entry={chosen} menu={MENU} onWrite={onWrite} />
    </QueryClientProvider>);
    await userEvent.click(screen.getByText("Call settings"));
    await userEvent.type(screen.getByRole("spinbutton", { name: "Temperature" }), "1");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Reasoning effort" }), "high");
    await userEvent.type(screen.getByRole("spinbutton", { name: "Timeout (seconds)" }), "180");
    await userEvent.click(screen.getByRole("button", { name: "Save call settings" }));
    expect(onWrite).toHaveBeenCalledWith({ connection: "Local", model: "chatgpt/gpt-6.1-sol",
      temperature: 1, reasoning_effort: "high", timeout_seconds: 180 });
  });

  it("says the defaults when nothing is tuned, and clearing a field drops it", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ ok: true, says: "", values: [] }) }));
    const tuned = { ...chosen, shown: { ...chosen.shown, value: { connection: "Local", model: "chatgpt/gpt-6.1-sol", temperature: 1 } } } as unknown as Entry;
    const onWrite = vi.fn();
    const { rerender } = render(<QueryClientProvider client={new QueryClient()}>
      <ModelPicker entry={chosen} menu={MENU} onWrite={onWrite} />
    </QueryClientProvider>);
    expect(screen.getByText("Installation defaults")).toBeTruthy();
    rerender(<QueryClientProvider client={new QueryClient()}>
      <ModelPicker entry={tuned} menu={MENU} onWrite={onWrite} />
    </QueryClientProvider>);
    expect(screen.getByText("Temperature 1")).toBeTruthy();
    await userEvent.click(screen.getByText("Call settings"));
    await userEvent.clear(screen.getByRole("spinbutton", { name: "Temperature" }));
    await userEvent.click(screen.getByRole("button", { name: "Save call settings" }));
    expect(onWrite).toHaveBeenCalledWith({ connection: "Local", model: "chatgpt/gpt-6.1-sol" });
  });

  it("offers no call settings for the default", () => {
    render(<QueryClientProvider client={new QueryClient()}>
      <ModelPicker entry={ENTRY} menu={{ ...MENU, sections: [] } as unknown as Menu} onWrite={vi.fn()} />
    </QueryClientProvider>);
    expect(screen.queryByText("Call settings")).toBeNull();
  });
});
