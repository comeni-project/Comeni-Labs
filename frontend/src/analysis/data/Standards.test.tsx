import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";

import { analysis } from "./fixtures";

/** Standard references (issue 514): one row per set, its state from the server's disk. */

const served = vi.hoisted(() => ({ value: {} as unknown }));
const posted = vi.hoisted(() => vi.fn());
vi.mock("../../api/client", () => ({
  get: vi.fn(async () => served.value),
  post: vi.fn(async (url: string) => { posted(url); return {}; }),
}));

import { Standards } from "./Standards";

const FILES = [
  { type_id: "annotation.gtf", name: "Homo_sapiens.GRCh38.116.gtf", size: 141121632, licence: "Ensembl data, no restrictions", path: null },
  { type_id: "genome.fasta", name: "Homo_sapiens.GRCh38.dna.primary_assembly.fa", size: 881211416, licence: "Ensembl data, no restrictions", path: null },
];
const set = (status: object, over: object = {}) => ({ set: "grch38-ensembl-116", label: "Human GRCh38 · Ensembl 116",
                                                      size: 1022333048, files: FILES, status, ...over });

function shown(value: unknown, data = analysis()) {
  served.value = value;
  const onUse = vi.fn();
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <Standards data={data} onUse={onUse} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return onUse;
}

beforeEach(() => posted.mockClear());

it("an absent set offers Download, which asks the server to fetch it", async () => {
  shown({ enabled: true, available: true, sets: [set({ state: "absent", total: 1022333048 })] });
  const row = await screen.findByRole("listitem", { name: "Human GRCh38 · Ensembl 116" });
  expect(row).toHaveTextContent("to download");
  fireEvent.click(within(row).getByRole("button", { name: "Download" }));
  await vi.waitFor(() => expect(posted).toHaveBeenCalledWith("/data/standards/grch38-ensembl-116/download"));
  // Still absent on the server until the worker starts: the row says so rather than offering it again.
  expect(await within(row).findByText("Starting…")).toBeTruthy();
});

it("switched off, the set cannot be downloaded and the panel says where to switch it on", async () => {
  shown({ enabled: false, available: true, sets: [set({ state: "absent" })] });
  expect(await screen.findByRole("button", { name: "Download" })).toBeDisabled();
  expect(screen.getByRole("link", { name: "Download standard references" })).toHaveAttribute("href", "/settings#registry");
});

it("a download in progress shows its share; a failed one says why and offers Retry", async () => {
  shown({ enabled: true, available: true, sets: [
    set({ state: "downloading", done: 511166524, total: 1022333048 }),
    set({ state: "failed", why: "a.gtf does not match the registry's checksum" }, { set: "other", label: "Mouse" }),
  ] });
  expect(await screen.findByRole("progressbar", { name: "Downloading Human GRCh38 · Ensembl 116" })).toHaveAttribute("aria-valuenow", "50");
  const mouse = screen.getByRole("listitem", { name: "Mouse" });
  expect(within(mouse).getByRole("alert")).toHaveTextContent("checksum");
  expect(within(mouse).getByRole("button", { name: "Retry" })).toBeTruthy();
});

it("a ready set is used in this analysis, and reads In use once its files are the references", async () => {
  const ready = set({ state: "ready" }, { files: FILES.map((f) => ({ ...f, path: `/refs/grch38/${f.name}` })) });
  const onUse = shown({ enabled: true, available: true, sets: [ready] });
  fireEvent.click(await screen.findByRole("button", { name: "Use in this analysis" }));
  expect(onUse).toHaveBeenCalledWith("grch38-ensembl-116");
});

it("a set whose files are this analysis's references reads In use", async () => {
  const ready = set({ state: "ready" }, { files: FILES.map((f) => ({ ...f, path: `/refs/grch38/${f.name}` })) });
  shown({ enabled: true, available: true, sets: [ready] }, analysis({ references: FILES.map((f) => ({
    path: `/refs/grch38/${f.name}`, name: f.name, type_id: f.type_id, origin: "you", facts: [], measured: true })) }));
  expect(await screen.findByText(/In use/)).toBeTruthy();
});
