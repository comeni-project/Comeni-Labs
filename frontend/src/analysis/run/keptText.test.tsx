import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, expect, it, vi } from "vitest";

import { keptText, useKeptDrawing } from "./useRuns";

const YAML = "schema_version: 11\n";
let drawn: unknown[] = [];

function stub() {
  drawn = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith("/artifact")) return { ok: true, status: 200, json: async () => ({ text: YAML, sections: [] }) };
    if (url.endsWith("/pipeline/drawing")) {
      drawn.push(JSON.parse(String(init?.body)));
      return { ok: true, status: 200, json: async () => ({ steps: [] }) };
    }
    return { ok: false, status: 404, json: async () => ({}) };
  }));
}
afterEach(() => vi.unstubAllGlobals());

it("the kept pipeline is its file's text, not the route's JSON around it", async () => {
  stub();
  expect(await keptText("d1")).toBe(YAML);
});

it("Home's preview draws the kept pipeline from its text", async () => {
  stub();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  const { result } = renderHook(() => useKeptDrawing("d1", true), { wrapper });
  await waitFor(() => expect(result.current.isSuccess).toBe(true));
  expect(drawn).toEqual([{ text: YAML }]);
});
