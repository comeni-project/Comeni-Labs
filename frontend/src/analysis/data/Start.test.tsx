import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";

const forge = vi.hoisted(() => ({ on: true }));
const locate = vi.hoisted(() => ({ items: [] as { name: string; kind: string; folders: string[] }[] }));

vi.mock("../../api/client", () => ({
  post: vi.fn(async () => ({ items: locate.items, complete: true })),
  get: vi.fn(async (url: string) => {
    if (url === "/health/forge") return { on: forge.on };
    if (url === "/data/tree") return { path: null, files: 0, folders: [{ name: "data", path: "/d", files: 0, folders: 2, looks_like: [] }] };
    if (url === "/data/tree?path=%2Fd") return { path: "/d", files: 0, folders: [
      { name: "reads", path: "/d/reads", files: 10, folders: 0, looks_like: [{ type_id: "fastq.reads", count: 10 }] },
      { name: "reference", path: "/d/reference", files: 2, folders: 0,
        looks_like: [{ type_id: "annotation.gtf", count: 1 }, { type_id: "genome.fasta", count: 1 }] }] };
    if (url === "/data/readers") return [{ id: "fastq", by: "code", type_id: "fastq.reads", extensions: [".fastq", ".fq"], compressed: [".gz"],
                                           measures: ["paired", "read_length"] }];
    if (url === "/data/reference-types") return ["annotation.gtf", "genome.fasta"];
    if (url.endsWith("/vocabulary")) return { names: { "fastq.reads": "sequencing reads (FASTQ)", "genome.fasta": "reference genome (FASTA)",
                                                        "annotation.gtf": "gene annotation (GTF)" } };
    return {};
  }),
}));

import { Start } from "./Start";

it("picks folders on the page, each saying what it looks like, then reads them (board 2026-11-16)", async () => {
  const onTick = vi.fn();
  render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><Start ticked={[]} onTick={onTick} /></QueryClientProvider></MemoryRouter>);
  const folders = await screen.findByRole("region", { name: "Folders" });
  expect(await within(folders).findByText("10 · sequencing reads (FASTQ)")).toBeTruthy();
  expect(within(folders).getByText("reference genome (FASTA)")).toBeTruthy();
  fireEvent.click(within(folders).getByRole("checkbox", { name: "Use reads" }));
  fireEvent.click(within(folders).getByText("reference", { selector: "label" }));
  expect(within(folders).getByRole("checkbox", { name: "Use reference" })).toBeChecked();
  expect(within(folders).getByText("2 folders", { selector: "b" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Read these folders" }));
  expect(onTick).toHaveBeenCalledWith(["/d/reads", "/d/reference"]);
  const types = screen.getByRole("region", { name: "Data types" });
  expect(await within(types).findByText("sequencing reads (FASTQ)")).toBeTruthy();
  expect(within(types).getByText(/\.fastq \.fq, and \.gz/)).toBeTruthy();
});

it("with the forge off, no link to add a reader", async () => {
  forge.on = false;
  render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><Start ticked={[]} onTick={vi.fn()} /></QueryClientProvider></MemoryRouter>);
  const types = await screen.findByRole("region", { name: "Data types" });
  await within(types).findByText("sequencing reads (FASTQ)");
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.queryByText(/Add a reader in the Forge/)).toBeNull();
  forge.on = true;
});

it("with the forge on, the link to add a reader stays", async () => {
  render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><Start ticked={[]} onTick={vi.fn()} /></QueryClientProvider></MemoryRouter>);
  expect(await screen.findByText(/Add a reader in the Forge/)).toBeTruthy();
});

function start(onTick = vi.fn()) {
  render(<MemoryRouter><QueryClientProvider client={new QueryClient()}><Start ticked={[]} onTick={onTick} /></QueryClientProvider></MemoryRouter>);
  return onTick;
}

it("a folder that holds only folders can be ticked, which ticks the folders in it with files", async () => {
  start();
  const folders = await screen.findByRole("region", { name: "Folders" });
  const parent = await within(folders).findByRole("checkbox", { name: "Use data and the folders in it" });
  await within(folders).findByRole("checkbox", { name: "Use reads" });
  fireEvent.click(parent);
  await waitFor(() => expect(within(folders).getByRole("checkbox", { name: "Use reads" })).toBeChecked());
  expect(within(folders).getByRole("checkbox", { name: "Use reference" })).toBeChecked();
  expect(within(folders).getByText("2 folders", { selector: "b" })).toBeTruthy();
  expect(parent).toBeChecked();
});

it("says where the folders are, and nothing filler", async () => {
  start();
  const folders = await screen.findByRole("region", { name: "Folders" });
  expect(await within(folders).findByText("in /d")).toBeTruthy();
  expect(within(folders).getByText("Nothing ticked yet")).toBeTruthy();
  expect(screen.queryByRole("region", { name: "Elsewhere" })).toBeNull();
});

type Entry = { isFile: boolean; isDirectory: boolean; name: string; file?: (ok: (f: File) => void) => void;
               createReader?: () => { readEntries: (ok: (e: Entry[]) => void) => void } };
const fileEntry = (file: File): Entry => ({ isFile: true, isDirectory: false, name: file.name, file: (ok) => ok(file) });
const folderEntry = (name: string, children: Entry[]): Entry => ({
  isFile: false, isDirectory: true, name,
  createReader: () => { let given = false; return { readEntries: (ok) => { ok(given ? [] : children); given = true; } }; },
});
const dropOf = (entries: Entry[]) => ({
  types: ["Files"], files: [], dropEffect: "none",
  items: entries.map((e) => ({ kind: "file", webkitGetAsEntry: () => e, getAsFile: () => null })),
});
const reads = () => folderEntry("reads", [fileEntry(new File(["@r1"], "s1_R1.fastq.gz"))]);

it("dropping a folder ticks it where it lies", async () => {
  locate.items = [{ name: "reads", kind: "folder", folders: ["/d/reads"] }];
  start();
  const area = await screen.findByTestId("drop-area");
  fireEvent.dragEnter(area, { dataTransfer: { types: ["Files"] } });
  expect(area.dataset.over).toBe("true");
  expect(area.textContent).toContain("Let go to tick where it is");
  fireEvent.drop(area, { dataTransfer: dropOf([reads()]) });
  const folders = screen.getByRole("region", { name: "Folders" });
  await waitFor(() => expect(within(folders).getByRole("checkbox", { name: "Use reads" })).toBeChecked());
});

it("a dropped folder that is not in the data folder says so, and ticks nothing", async () => {
  locate.items = [{ name: "reads", kind: "folder", folders: [] }];
  start();
  fireEvent.drop(await screen.findByTestId("drop-area"), { dataTransfer: dropOf([reads()]) });
  expect(await screen.findByText("Comeni cannot find reads in its data folders. It reads files only there.")).toBeTruthy();
  expect(screen.getByText("Nothing ticked yet")).toBeTruthy();
});

it("a dropped folder found in two places asks which", async () => {
  locate.items = [{ name: "reads", kind: "folder", folders: ["/d/reads", "/d/old/reads"] }];
  start();
  fireEvent.drop(await screen.findByTestId("drop-area"), { dataTransfer: dropOf([reads()]) });
  fireEvent.click(await screen.findByRole("button", { name: "/d/old/reads" }));
  expect(screen.getByText("1 folder", { selector: "b" })).toBeTruthy();
});

it("data types are a search over names and extensions", async () => {
  start();
  const types = await screen.findByRole("region", { name: "Data types" });
  await within(types).findByText("sequencing reads (FASTQ)");
  expect(screen.queryByRole("region", { name: "What Comeni reads" })).toBeNull();
  const box = within(types).getByRole("searchbox", { name: "Find a type or extension" });
  fireEvent.change(box, { target: { value: ".gtf" } });
  expect(within(types).queryByText("sequencing reads (FASTQ)")).toBeNull();
  expect(within(types).getByText("gene annotation (GTF)")).toBeTruthy();
  fireEvent.change(box, { target: { value: "nothing like it" } });
  expect(within(types).getByText("No type matches")).toBeTruthy();
});
