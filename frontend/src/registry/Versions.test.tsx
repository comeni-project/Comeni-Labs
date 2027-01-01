import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { makeClient } from "../app/queryClient";
import { routes } from "../app/router";

const VERSIONS = {
  using: "v0.9.3", wanted: "latest", checked_at: "2027-01-01T11:02:00Z", problem: null,
  releases: [
    { tag: "v0.9.3", published_at: "2026-12-26T14:13:52Z", notes: "Each data type lists its file extensions.", in_use: true,
      signature: "verified", compare_url: "https://github.com/x/y/compare/v0.9.2...v0.9.3" },
    { tag: "v0.9.2", published_at: "2026-12-21T21:31:25Z", notes: "featureCounts counts read pairs.", in_use: false,
      signature: null, compare_url: null },
  ],
};
const MENU = { pages: [], sections: [{ key: "registry", title: "Registry", lede: "", order: 1, served_by: "mendel", page: "registry",
  entries: [{ setting: { key: "registry.release", label: "Registry version", consequence: "New pipelines follow it. Pipelines you already built keep their version.",
                         default: "latest" }, shown: { value: "latest", source: "default", locked: false } }] }] };

function at(forgeOn = false, path = "/registry/versions") {
  const writes: { url: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const u = String(url);
    if (init?.method === "PUT") writes.push({ url: u, body: JSON.parse(String(init.body)) });
    const body = u.endsWith("/health/forge") ? { on: forgeOn } : u.endsWith("/registry/versions") ? VERSIONS
      : u.endsWith("/api/settings") ? MENU : u.includes("/settings/") ? { value: "v0.9.3" } : {};
    return { ok: true, status: 200, json: async () => body };
  }));
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(<QueryClientProvider client={makeClient()}><RouterProvider router={router} /></QueryClientProvider>);
  return { writes, router };
}

afterEach(() => vi.unstubAllGlobals());

it("lists each release, newest first, the one in use and the signed ones marked", async () => {
  at();
  const list = await screen.findByRole("list", { name: "Releases" });
  const rows = within(list).getAllByRole("button");
  expect(rows.map((r) => r.textContent?.match(/v\d+\.\d+\.\d+/)?.[0])).toEqual(["v0.9.3", "v0.9.2"]);
  expect(rows[0].textContent).toContain("in use");
  expect(rows[0].textContent).toContain("signed");
  expect(rows[1].textContent).not.toContain("signed");
});

it("shows a release's notes and its compare link; another on click", async () => {
  at();
  const changed = await screen.findByRole("region", { name: "What changed" });
  expect(within(changed).getByText("Each data type lists its file extensions.")).toBeTruthy();
  expect(within(changed).getByRole("link", { name: /Compare v0\.9\.2…v0\.9\.3/ }).getAttribute("href"))
    .toBe("https://github.com/x/y/compare/v0.9.2...v0.9.3");
  fireEvent.click(within(screen.getByRole("list", { name: "Releases" })).getAllByRole("button")[1]);
  expect(await within(changed).findByText("featureCounts counts read pairs.")).toBeTruthy();
});

it("says which version new pipelines use, and staying on one writes the setting", async () => {
  const { writes } = at();
  expect(await screen.findByText("New pipelines follow it. Pipelines you already built keep their version.")).toBeTruthy();
  fireEvent.change(screen.getByRole("combobox", { name: "New pipelines use" }), { target: { value: "v0.9.3" } });
  await waitFor(() => expect(writes).toEqual([{ url: "/api/settings/registry.release", body: { value: "v0.9.3" } }]));
});

it("is a Registry page for everyone; Releases with the forge off leads here", async () => {
  const { router } = at(false, "/registry/releases");
  await waitFor(() => expect(router.state.location.pathname).toBe("/registry/versions"));
  const pages = await screen.findByRole("list", { name: "Registry pages" });
  expect(within(pages).getByRole("link", { name: "Versions" })).toBeTruthy();
});
