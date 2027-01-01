import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { makeClient } from "../app/queryClient";
import { routes } from "../app/router";

const SUMMARY = (id: string, state: string, waiting = 0) => ({
  id, subject: id === "p1" ? "samtools" : "fastp", pieces: ["tool:samtools/sort", "tool:samtools/index"],
  reason: "update", state, waiting, tests: state === "reviewing" ? true : null, failure: null,
  opened_at: "2026-12-10T10:00:00Z" });

const ITEM = (key: string, status: string, value: unknown, registry: unknown, actor = "ai") => ({
  key, piece: key.split(":")[0], status, value, registry,
  revisions: [{ n: 1, move: "draft", actor, value, because: actor === "ai" ? "main.nf takes it" : null, by: null }] });

const PROPOSAL = {
  id: "p1", subject: "samtools", reason: { kind: "import" }, state: "reviewing",
  pieces: [{ kind: "tool", id: "samtools/sort", waiting: 1, items: [
    ITEM("contract:input:bam", "proposed", { name: "bam" }, null),
    ITEM("contract:process", "approved", { nf_process: "SAMTOOLS_SORT" }, { nf_process: "SAMTOOLS_SORT" }, "registry"),
  ] }],
  assembly: "abc123", tests: { digest: "abc123", passed: true, says: null }, failure: null,
  pull_request: null, ready: ["samtools/sort: contract:input:bam waits for you"], events: [{ kind: "opened", data: {}, by: "ana" }],
};

const SAMPLES = [
  { digest: "d".repeat(64), origin: "public", name: "a.tsv", case: "a", marked_by: "ana", marked_at: "2026-12-13T10:00:00Z" },
  { digest: "e".repeat(64), origin: "person", name: null, case: null, marked_by: "ana", marked_at: "2026-12-13T10:01:00Z" },
];

const CONVERSATION = { conversation_id: "c1", mode: "review_after", working: false, version: 1, turns: [], events: [] };

function at(path: string, forgeOn = true, proposal: unknown = PROPOSAL) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal("EventSource", class { onmessage = null; onerror = null; addEventListener() {} close() {} });
  vi.stubGlobal("fetch", vi.fn().mockImplementation((url: string, init?: RequestInit) => {
    const u = String(url);
    calls.push({ url: u, method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null });
    const body = u.endsWith("/health/forge") ? { on: forgeOn }
      : u.endsWith("/forge/proposals") ? { proposals: [SUMMARY("p1", "reviewing", 3), SUMMARY("p2", "drafting")] }
        : u.includes("/conversation") ? CONVERSATION
          : u.includes("/upstream") ? []
            : u.endsWith("/samples") && (init?.method ?? "GET") === "GET" ? SAMPLES
              : u.endsWith("/samples") ? SAMPLES[1] : proposal;
    return Promise.resolve({ ok: true, status: 200, json: async () => body });
  }));
  render(
    <QueryClientProvider client={makeClient()}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
    </QueryClientProvider>,
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

it("the dashboard puts what needs you first, by tab", async () => {
  at("/forge");
  const needs = await screen.findByRole("region", { name: "Needs you" });
  const row = within(needs).getByRole("link", { name: /samtools/ });
  expect(row.getAttribute("href")).toBe("/forge/p1");
  expect(within(needs).getByText("3 choices wait")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Working/ }));
  expect(within(await screen.findByRole("region", { name: "Working" })).getByRole("link", { name: /fastp/ })).toBeTruthy();
});

it("the forge page with the forge off goes to the Registry", async () => {
  at("/forge", false);
  await waitFor(() => expect(document.title).toMatch(/^Registry/));
  expect(screen.queryByText(/make dev/)).toBeNull();
});

it("a proposal link with the forge off goes to the Registry", async () => {
  at("/forge/p1", false);
  await waitFor(() => expect(document.title).toMatch(/^Registry/));
});

it("a proposal marks the AI's choice with its reason, and Accept decides that revision", async () => {
  const calls = at("/forge/p1");
  const contract = await screen.findByRole("region", { name: "The contract" });
  expect(within(contract).getByText("main.nf takes it")).toBeTruthy();
  expect(within(contract).getByText("1 unchanged from the registry")).toBeTruthy();
  fireEvent.click(within(contract).getByRole("button", { name: "Accept" }));
  await vi.waitFor(() => expect(calls.find((c) => c.url.endsWith("/forge/proposals/p1/items"))?.body)
    .toEqual({ ref: "tool:samtools/sort", item: "contract:input:bam", move: "approve", expected: 1 }));
});

it("publishing waits while a choice waits, and says why", async () => {
  at("/forge/p1");
  const actions = await screen.findByRole("region", { name: "Tests and pull request" });
  expect((within(actions).getByRole("button", { name: "Publish" }) as HTMLButtonElement).disabled).toBe(true);
  expect(within(actions).getByText("samtools/sort: contract:input:bam waits for you")).toBeTruthy();
});

it("after the assistant read a file of yours, publishing waits for you to confirm none of it is there", async () => {
  const calls = at("/forge/p1", true, { ...PROPOSAL, state: "reviewing", ready: [], read_own: true });
  const actions = await screen.findByRole("region", { name: "Tests and pull request" });
  const publish = within(actions).getByRole("button", { name: "Publish" }) as HTMLButtonElement;
  expect(publish.disabled).toBe(true);
  fireEvent.click(within(actions).getByRole("checkbox"));
  expect(publish.disabled).toBe(false);
  fireEvent.click(publish);
  await vi.waitFor(() => expect(calls.find((c) => c.url.endsWith("/forge/proposals/p1/publish"))?.body)
    .toEqual({ no_own_data: true }));
});

it("the forge's chat sits beside the proposal", async () => {
  at("/forge/p1");
  expect(await screen.findByRole("region", { name: "The forge's chat" })).toBeTruthy();
});

it("a measuring piece's code reads and is changed as text, its kind beside its id", async () => {
  const code = "def confirms(first):\n    return True\n";
  const calls = at("/forge/p1", true, { ...PROPOSAL, subject: "bed",
    pieces: [{ kind: "format", id: "bed", waiting: 1, items: [ITEM("code:bed.py", "proposed", code, null)] }] });
  const contract = await screen.findByRole("region", { name: "The contract" });
  expect(within(contract).getByText("· format")).toBeTruthy();
  expect(within(contract).getByText((_, el) => el?.tagName === "PRE" && el.textContent === code)).toBeTruthy();
  fireEvent.click(within(contract).getByRole("button", { name: "Change" }));
  const box = within(contract).getByRole("textbox");
  expect((box as HTMLTextAreaElement).value).toBe(code);
  fireEvent.change(box, { target: { value: "def confirms(first):\n    return False\n" } });
  expect(within(contract).queryByText("This is not valid JSON yet.")).toBeNull();
  fireEvent.click(within(contract).getByRole("button", { name: "Save" }));
  await vi.waitFor(() => expect(calls.find((c) => c.url.endsWith("/forge/proposals/p1/items"))?.body)
    .toEqual({ ref: "format:bed", item: "code:bed.py", move: "change", expected: 1,
               value: "def confirms(first):\n    return False\n" }));
});

it("a measuring piece's samples: a public one by name, your own by fingerprint, read where it lies", async () => {
  const calls = at("/forge/p1", true, { ...PROPOSAL, subject: "seqtab",
    pieces: [{ kind: "format", id: "seqtab", waiting: 0, items: [] }] });
  const region = await screen.findByRole("region", { name: "Samples" });
  expect(await within(region).findByText("a.tsv")).toBeTruthy();
  expect(within(region).getByText(/your file eeeeeeeeeeee/)).toBeTruthy();
  expect(within(region).getByText(/its start goes to the model/i)).toBeTruthy();
  fireEvent.change(within(region).getByRole("textbox", { name: "Your file's path" }),
    { target: { value: "/data/run1/s.tsv" } });
  fireEvent.click(within(region).getByRole("button", { name: "Use my file" }));
  await vi.waitFor(() => expect(calls.find((c) => c.url.endsWith("/samples") && c.method === "POST")?.body)
    .toEqual({ path: "/data/run1/s.tsv", own: true }));
  fireEvent.change(within(region).getByRole("textbox", { name: "A public file's address" }),
    { target: { value: "https://example.org/a.tsv" } });
  fireEvent.click(within(region).getByRole("button", { name: "Add a public file" }));
  await vi.waitFor(() => expect(calls.filter((c) => c.url.endsWith("/samples") && c.method === "POST").map((c) => c.body))
    .toContainEqual({ url: "https://example.org/a.tsv" }));
  fireEvent.click(within(region).getAllByRole("button", { name: "Remove" })[1]);
  await vi.waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.url.endsWith(`/samples/${"e".repeat(64)}`))).toBe(true));
  fireEvent.click(within(region).getByRole("button", { name: "Record expected reports" }));
  await vi.waitFor(() => expect(calls.some((c) => c.url.endsWith("/record") && c.method === "POST")).toBe(true));
});

it("a tool's proposal has no samples section", async () => {
  at("/forge/p1");
  await screen.findByRole("region", { name: "The contract" });
  expect(screen.queryByRole("region", { name: "Samples" })).toBeNull();
});
