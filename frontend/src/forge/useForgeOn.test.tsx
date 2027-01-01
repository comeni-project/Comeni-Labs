import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ForgeOnly } from "./useForgeOn";

function at(answer: () => Promise<unknown>) {
  const fetch = vi.fn().mockImplementation(answer);
  vi.stubGlobal("fetch", fetch);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><ForgeOnly><a href="/forge">door</a></ForgeOnly></QueryClientProvider>);
  return fetch;
}
const answers = (body: unknown, ok = true) => () => Promise.resolve({ ok, status: ok ? 200 : 500, json: async () => body });

afterEach(() => vi.unstubAllGlobals());

it("shows the door when the forge is on", async () => {
  at(answers({ on: true }));
  expect(await screen.findByText("door")).toBeTruthy();
});

it("hides the door when the forge is off", async () => {
  const fetch = at(answers({ on: false }));
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.queryByText("door")).toBeNull();
});

it("hides the door while the switch is unknown", () => {
  at(() => new Promise(() => {}));
  expect(screen.queryByText("door")).toBeNull();
});

it("hides the door when the switch cannot be read", async () => {
  const fetch = at(answers({ detail: "down" }, false));
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.queryByText("door")).toBeNull();
});
