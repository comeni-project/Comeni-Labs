import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { RegisteredTests } from "./RegisteredTests";

/** A registered test finds its runs by its fingerprint, the key its upload carries, never by the
 *  run's display name (keys and one source, decision 1). */

afterEach(() => vi.unstubAllGlobals());

const TEST = { name: "fastqc_single", feeds: ["reads"], expects: ["fastqc/*.html"] };
const CASE = { name: "fastqc_single", fingerprint: "fp-1", run_name: "registry test: fastqc_single" };

function show(runs: object[], sent: { url: string; body?: unknown }[] = []) {
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    sent.push({ url: String(url), body: init?.body });
    const answer = (body: unknown) => ({ ok: true, status: 200, json: async () => body });
    if (String(url).includes("/tool-tests/prepare")) return answer({ bundle: btoa("zip"), params: {}, run_name: CASE.run_name });
    if (String(url).includes("/tool-tests")) return answer([CASE]);
    if (String(url).includes("/api/artifacts")) return answer({ artifact_id: "a1" });
    if (String(url).endsWith("/api/runs") && init?.method === "POST") return answer({ run_id: "r-new" });
    if (String(url).includes("/api/runs?")) {
      const test = new URLSearchParams(String(url).split("?")[1]).get("test");
      const mine = runs.filter((r) => (r as { test?: string }).test === test);
      return answer({ runs: mine, total: mine.length });
    }
    return answer({ files: [], total: 0 });
  }));
  render(<QueryClientProvider client={new QueryClient()}><RegisteredTests toolId="nf-core/fastqc@0.12.1" tests={[TEST as never]} /></QueryClientProvider>);
}

it("finds its earlier run by its fingerprint, whatever the run was called", async () => {
  show([{ id: "r1", name: "renamed since", test: "fp-1", sent_by: "registry", phase: "succeeded",
          submitted_at: "2026-12-31T10:00:00Z" }]);
  const section = await screen.findByRole("region", { name: "Test fastqc_single" });
  expect(await within(section).findByRole("button", { name: "Run again" })).toBeTruthy();
});

it("launching uploads the test's fingerprint as what sent the run", async () => {
  const sent: { url: string; body?: unknown }[] = [];
  show([], sent);
  const section = await screen.findByRole("region", { name: "Test fastqc_single" });
  const start = await within(section).findByRole("button", { name: "Run test" }) as HTMLButtonElement;
  await waitFor(() => expect(start.disabled).toBe(false));  // once its runs have answered
  fireEvent.click(start);
  await waitFor(() => expect(sent.some((s) => s.url.includes("/api/artifacts"))).toBe(true));
  const form = sent.find((s) => s.url.includes("/api/artifacts"))!.body as FormData;
  expect([form.get("sent_by"), form.get("test")]).toEqual(["registry", "fp-1"]);
});
