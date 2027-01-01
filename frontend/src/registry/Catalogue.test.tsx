import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { makeClient } from "../app/queryClient";
import { routes } from "../app/router";

const row = (path: string, state: string, extra: object = {}) => ({
  source: "nf-core", path, name: path, description: `${path} does a thing`,
  formats_in: ["fastq"], formats_out: ["bam"], mentions_in: [], mentions_out: [],
  tool_version: "1.0", state,
  registry_version: null, contract_id: null, problems: [], ...extra,
});

const SYNC = { outcome: "ok", started_at: "2026-10-29T10:00:00Z",
               finished_at: "2026-10-29T10:01:00Z", commit: "abc", error: null, stale: false };

const PAGE = {
  rows: [
    row("star/align", "imported", { contract_id: "nf-core/star/align@2.7.11b",
                                    registry_version: "2.7.11b", tool_version: "2.7.11b" }),
    row("quast", "not_imported"),
  ],
  total: 2,
  counts: {
    states: { imported: 1, update_available: 0, not_imported: 1, unknown: 0, gone_upstream: 0,
              in_review: 1, merged_not_released: 0 },
    topics: { alignment: 1, assembly: 1 }, no_topic: 3, suites: { star: 1, quast: 1, gatk4: 65 },
    reads: { fastq: 2, bam: 1 }, makes: { bam: 1, vcf: 1 }, sources: { "nf-core": 2 },
  },
  last_good: SYNC, last: SYNC, next_offset: null, registry_at: "v0.4.0-37-g98b4566",
  wider: 0, aliases: { fq: "fastq" },
};

const LINKS = [{ reads: "fastq", makes: "bam", modules: 2 }];
const CHOICES = { types: [], roles: [], tools: [
  { id: "nf-core/star/align@2.7.11b", roles: ["alignment"], reads: [], makes: [],
    feeds: ["nf-core/samtools/sort@1.24"] },
  { id: "nf-core/samtools/sort@1.24", roles: ["bam_sorting"], reads: [], makes: [], feeds: [] },
] };
const FITS = { row: {}, module: {}, fits: { takes_from: [{ path: "star/align", via: "fastq" }], feeds: [] } };

function at(page: unknown = PAGE, entry = "/registry", forgeOn = true) {
  const fetch = vi.fn().mockImplementation((url: string) => {
    const reply = url.endsWith("/health/forge") ? { on: forgeOn }
      : url.includes("/catalogue/flow") ? LINKS
      : url.includes("/registry/choices") ? CHOICES
        : url.includes("/catalogue/nf-core/") ? FITS
          // The selected tool's own page, for its registered tests (none here).
          : url.includes("/registry/tools/") ? { id: url.split("/registry/tools/")[1], tests: [] } : page;
    return Promise.resolve({ ok: true, json: async () => reply });
  });
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={makeClient()}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [entry] })} />
    </QueryClientProvider>,
  );
  return fetch;
}

afterEach(() => vi.unstubAllGlobals());

it("renders rows, counts and the last sync", async () => {
  at();
  expect(await screen.findByRole("row", { name: /star\/align/ })).toBeTruthy();
  expect(screen.getByRole("row", { name: /quast/ })).toBeTruthy();
  const states = screen.getByRole("group", { name: /^In your registry/ });
  expect(within(states).getByRole("checkbox", { name: /In your registry/ }).closest("label")!.textContent).toContain("1");
  expect(screen.getByText(/2 of 2/)).toBeTruthy();
  expect(screen.getByText(/synced/)).toBeTruthy();
});

it("states tick together, write the URL, and refetch (2026-11-17)", async () => {
  const fetch = at();
  const states = await screen.findByRole("group", { name: /^In your registry/ });
  fireEvent.click(within(states).getByRole("checkbox", { name: /Not in your registry/ }));
  fireEvent.click(within(states).getByRole("checkbox", { name: /^In your registry/ }));
  await vi.waitFor(() => expect(fetch.mock.calls.some(([url]) =>
    String(url).includes("state=not_imported") && String(url).includes("state=imported"))).toBe(true));
});

it("the filters ticked show in the search bar: one comes off alone, Clear all takes the rest", async () => {
  at(PAGE, "/registry?state=imported&topic=alignment&source=pegi3s");
  fireEvent.click(await screen.findByRole("button", { name: "Remove topic alignment" }));
  await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Remove topic alignment" })).toBeNull());
  expect(screen.getByRole("button", { name: "Remove source pegi3s" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Remove registry in your registry" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Clear all" }));
  await vi.waitFor(() => expect(screen.queryByRole("button", { name: /^Remove / })).toBeNull());
});

it("a tool from a source that ships no module is listed, and says why it cannot be forged", async () => {
  at({ ...PAGE, rows: [{ ...PAGE.rows[0], source: "pegi3s", path: "mafft", name: "mafft", tool_version: "7.526", state: "not_imported", forgeable: false }] });
  expect(await screen.findByRole("row", { name: /mafft/ })).toBeTruthy();
  expect(screen.queryByText(/preview/)).toBeNull();
  expect(screen.getAllByText("7.526").length).toBeGreaterThan(0);
  // pegi3s ships an image, not a Nextflow module: no button that would be refused.
  expect(screen.queryByRole("button", { name: "Forge this" })).toBeNull();
  expect(screen.getByText(/pegi3s ships a container image, not a Nextflow module/)).toBeTruthy();
});

it("selecting a row fills the panel and links an imported tool", async () => {
  at();
  fireEvent.click(await screen.findByRole("row", { name: /star\/align/ }));
  const panel = screen.getByRole("region", { name: "Selected module" });
  // The tool's name opens its page; the action is the board's "Use in a build".
  const link = within(panel).getByRole("link", { name: "star/align" });
  expect(within(panel).getByRole("link", { name: "Use in a build" })).toBeTruthy();
  expect(link.getAttribute("href")).toBe("/registry/tools/nf-core/star/align@2.7.11b");
});

it("not imported offers Forge, which opens a proposal to import it", async () => {
  const fetch = at();
  fireEvent.click(await screen.findByRole("row", { name: /quast/ }));
  const panel = screen.getByRole("region", { name: "Selected module" });
  fireEvent.click(within(panel).getByRole("button", { name: "Forge this" }));
  await vi.waitFor(() => expect(fetch.mock.calls.some(([url, init]) =>
    String(url).endsWith("/forge/proposals") && init?.method === "POST"
    && JSON.parse(String(init.body)).kind === "import")).toBe(true));
});

it("the pull request states are filters like any other", async () => {
  at();
  const states = await screen.findByRole("group", { name: /^In your registry/ });
  expect(within(states).getByRole("checkbox", { name: /In review/ })).toBeTruthy();
  expect(within(states).queryByRole("checkbox", { name: /Merged, not released/ })).toBeNull();
});

it("before any sync it offers Sync now", async () => {
  at({ ...PAGE, rows: [], total: 0, last_good: null, last: null });
  expect(await screen.findByRole("button", { name: "Sync now" })).toBeTruthy();
  expect(screen.getByText(/not been synced yet/)).toBeTruthy();
});

it("opening the Registry asks the server to bring it up to date, once", async () => {
  const fetch = at();
  await screen.findByRole("group", { name: /^In your registry/ });
  const asked = fetch.mock.calls.filter(([url, init]) =>
    String(url).endsWith("/forge/catalogue/refresh") && (init as RequestInit | undefined)?.method === "POST");
  expect(asked).toHaveLength(1);
});

it("after a failed sync it says the catalogue is stale and why", async () => {
  at({ ...PAGE, last: { ...SYNC, outcome: "failed", error: "git clone failed", stale: true } });
  expect(await screen.findByText(/stale/)).toBeTruthy();
  expect(screen.getByText(/git clone failed/)).toBeTruthy();
});

it("a long format list is cut with a count", async () => {
  at({ ...PAGE, rows: [row("samtools/sort", "not_imported",
                           { formats_in: ["bam", "cram", "fa", "fasta", "sam"] })] });
  const sort = await screen.findByRole("row", { name: /samtools\/sort/ });
  expect(sort.textContent).toContain("fastabamcram+2→bam");
});

it("while a sync runs it says so and reads again until it ends", async () => {
  const fetch = at({ ...PAGE, last: { ...SYNC, outcome: "running", finished_at: null } });
  expect(await screen.findByText(/Syncing from nf-core/)).toBeTruthy();
  const before = fetch.mock.calls.length;
  await vi.waitFor(() => expect(fetch.mock.calls.length).toBeGreaterThan(before), { timeout: 4000 });
});

it("a first sync that failed says why", async () => {
  at({ ...PAGE, rows: [], total: 0, last_good: null,
       last: { ...SYNC, outcome: "failed", error: "git clone failed: no network" } });
  expect(await screen.findByText(/not been synced yet/)).toBeTruthy();
  expect(screen.getByText(/git clone failed: no network/)).toBeTruthy();
});

it("a suggestion becomes a chip that filters and can be removed", async () => {
  const fetch = at();
  const box = await screen.findByLabelText("Search modules");
  fireEvent.focus(box);
  fireEvent.change(box, { target: { value: "fastq to bam" } });
  fireEvent.mouseDown(await screen.findByRole("button", { name: /fastq → bam/ }));
  await vi.waitFor(() => expect(fetch.mock.calls.some(([url]) =>
    String(url).includes("reads=fastq") && String(url).includes("makes=bam"))).toBe(true));
  fireEvent.click(await screen.findByRole("button", { name: "Remove reads fastq" }));
  await vi.waitFor(() =>
    expect(screen.queryByRole("button", { name: "Remove reads fastq" })).toBeNull());
});

it("following a format filters the list, and picking it again lets go", async () => {
  const fetch = at();
  const flow = await screen.findByRole("region", { name: "How file formats connect" });
  fireEvent.click(within(flow).getByRole("button", { name: /^fastq/ }));
  await vi.waitFor(() =>
    expect(fetch.mock.calls.some(([url]) => /catalogue\?.*reads=fastq/.test(String(url)))).toBe(true));
  // The flow sets the panel's Takes: the same filter, ticked there.
  const takes = screen.getByRole("group", { name: /^Takes/ });
  await vi.waitFor(() => expect((within(takes).getByRole("checkbox", { name: /^fastq/ }) as HTMLInputElement).checked).toBe(true));
  // The picked format is a chip that lets go of it (board).
  fireEvent.click(await within(flow).findByRole("button", { name: /fastq ×/ }));
  await vi.waitFor(() => expect(within(flow).queryByRole("button", { name: /fastq ×/ })).toBeNull());
});

it("says how many more only mention a format, and offers them", async () => {
  const fetch = at({ ...PAGE, wider: 93 }, "/registry?reads=fastq");
  expect(await screen.findByText(/93 more only mention it/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Include them" }));
  await vi.waitFor(() =>
    expect(fetch.mock.calls.some(([url]) => String(url).includes("mentioned=true"))).toBe(true));
});

it("a format only mentioned is marked apart from a declared one", async () => {
  at({ ...PAGE, rows: [row("fastqc", "not_imported", { formats_in: [], mentions_in: ["fastq"] })] });
  const line = await screen.findByRole("row", { name: /fastqc/ });
  expect(within(line).getByText("fastq").className).toContain("pill-mention");
});

it("the preview says what fits with the registry", async () => {
  at();
  const panel = await screen.findByRole("region", { name: "Selected module" });
  expect(await within(panel).findByRole("button", { name: /star\/align/ })).toBeTruthy();
});


it("with the forge off, a tool not in the registry offers nothing", async () => {
  at({ ...PAGE, rows: [row("quast", "not_imported")] }, "/registry", false);
  const card = await screen.findByRole("region", { name: "Selected module" });
  expect(await within(card).findByText("Not in your registry")).toBeTruthy();
  await new Promise((r) => setTimeout(r, 20));
  expect(within(card).queryByRole("button", { name: "Forge this" })).toBeNull();
});

it("with the forge off, an update upstream is stated, not offered", async () => {
  at({ ...PAGE, rows: [row("star/align", "update_available", { tool_version: "2.7.11c", registry_version: "2.7.11b",
                                                               contract_id: "nf-core/star/align@2.7.11b" })] }, "/registry", false);
  const card = await screen.findByRole("region", { name: "Selected module" });
  expect(await within(card).findByText("Newer upstream: 2.7.11c")).toBeTruthy();
  expect(within(card).queryByRole("button", { name: "Update to 2.7.11c" })).toBeNull();
});

it("with the forge on, the forge actions stay", async () => {
  at({ ...PAGE, rows: [row("quast", "not_imported")] });
  const card = await screen.findByRole("region", { name: "Selected module" });
  expect(await within(card).findByRole("button", { name: "Forge this" })).toBeTruthy();
});

it("two rows with one path are told apart by source", async () => {
  at({ ...PAGE, rows: [row("fastqc", "imported", { description: "nf-core's FastQC" }),
                       row("fastqc", "not_imported", { source: "pegi3s", description: "pegi3s's FastQC" })] });
  const rows = await screen.findAllByRole("row", { name: /fastqc/ });
  expect(rows).toHaveLength(2);
  expect(within(rows[0]).getByText("nf-core")).toBeTruthy();
  expect(within(rows[1]).getByText("pegi3s")).toBeTruthy();
  fireEvent.click(rows[1]);
  const selected = await screen.findAllByRole("row", { selected: true });
  expect(selected).toHaveLength(1);
  expect(within(selected[0]).getByText("pegi3s")).toBeTruthy();
  const card = screen.getByRole("region", { name: "Selected module" });
  expect(await within(card).findByText("pegi3s's FastQC")).toBeTruthy();
});
