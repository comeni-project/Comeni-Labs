import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

// xterm needs a real canvas; the page's own choices are what is tested here.
vi.mock("./Terminal", async () => {
  const { forwardRef } = await import("react");
  return { Terminal: forwardRef((p: { label: string }, _ref) => <div role="region" aria-label={p.label} />) };
});
vi.mock("../../wiener/kinds", () => ({
  useWienerKinds: () => ({ data: undefined }),
  phaseOf: (_: unknown, phase: string) => ({ tone: phase === "failed" ? "wrong" : "done", ended: true }),
  hasEnded: () => true,
}));

import { ConsolePage } from "./ConsolePage";

const asked: string[] = [];
function page(phase = "succeeded", aiConfigured = false) {
  asked.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    asked.push(String(url));
    const body = String(url).includes("/settings/ai") ? { configured: aiConfigured }
      : String(url).includes("/commands") ? { commands: [] } : { tasks: [] };
    return { ok: true, status: 200, json: async () => body };
  }));
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ConsolePage draftId="d1" runId="b00b1f309bdcff7cd05e0dc56d43f964" phase={phase} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

it("the shell is closed until asked for, and says what it can do", async () => {
  page();
  const open = await screen.findByRole("button", { name: "Open a shell" });
  expect(screen.queryByRole("region", { name: "Shell in the run's folder" })).toBeNull();
  expect(screen.getByText("in runs/b00b1f30")).toBeTruthy();
  expect(screen.getByText("full access to this computer")).toBeTruthy();
  expect(asked.some((u) => u.includes("/terminal/commands"))).toBe(false);
  fireEvent.click(open);
  expect(await screen.findByRole("region", { name: "Shell in the run's folder" })).toBeTruthy();
});

it("a failed run with no model set does not open the assistant by itself", async () => {
  page("failed", false);
  await screen.findByRole("button", { name: "Open a shell" });
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.getByRole("button", { name: "Assistant" }).getAttribute("aria-pressed")).toBe("false");
});
