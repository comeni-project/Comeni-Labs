import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { NewAnalysis } from "./NewAnalysis";

/** The drop-to-start spec: each way takes what it can use, says plainly when handed something
 *  else, and a dropped folder is looked up under the data roots by name and size, never uploaded. */

type Entry = { isFile: boolean; isDirectory: boolean; name: string; file?: (ok: (f: File) => void) => void;
               createReader?: () => { readEntries: (ok: (e: Entry[]) => void) => void } };

const fileEntry = (file: File): Entry => ({ isFile: true, isDirectory: false, name: file.name, file: (ok) => ok(file) });
const folderEntry = (name: string, children: Entry[]): Entry => ({
  isFile: false, isDirectory: true, name,
  createReader: () => { let given = false; return { readEntries: (ok) => { ok(given ? [] : children); given = true; } }; },
});

/** What a browser hands a drop: the entries, and the top-level files as `File`s. */
function dropOf(entries: Entry[]) {
  const files = entries.filter((e) => e.isFile).map((e) => { let got: File | undefined; e.file!((f) => { got = f; }); return got!; });
  return {
    types: ["Files"],
    items: entries.map((e) => ({ kind: "file", webkitGetAsEntry: () => e, getAsFile: () => (e.isFile ? files.find((f) => f.name === e.name) : null) })),
    files,
    dropEffect: "none",
  };
}

let asked: { method: string; url: string; body: unknown }[];
let located: unknown;

beforeEach(() => {
  asked = [];
  located = { items: [], complete: true };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const body = init?.body && typeof init.body === "string" ? JSON.parse(init.body) : undefined;
    asked.push({ method: init?.method ?? "GET", url, body });
    const answer = url.endsWith("/settings/ai") ? { configured: false }
      : url.endsWith("/data/locate") ? located
        : url.endsWith("/pipeline/drafts/import") ? { draft_id: "imp1", differences: [] }
          : url.endsWith("/pipeline/drafts") ? { id: "new1" }
            : {};
    return { ok: true, status: 200, json: async () => answer };
  }));
});
afterEach(() => vi.unstubAllGlobals());

async function opened() {
  const router = createMemoryRouter([{ path: "/", element: <NewAnalysis look="header" /> },
                                     { path: "/a/:id/*", element: <p>opened analysis</p> }], { initialEntries: ["/"] });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <RouterProvider router={router} /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: "New analysis" }));
  const start = await screen.findByRole("dialog", { name: "New analysis" });
  const card = (title: string) => within(start).getByRole("region", { name: title });
  return { router, card };
}

const yml = new File(["schema_version: 11\n"], "pipeline.yml", { type: "application/yaml" });
const pdf = new File(["%PDF"], "report.pdf", { type: "application/pdf" });
const reads = new File(["@r\nA\n+\nI\n"], "L01_R1.fastq.gz");

it("a drag over a way says what letting go does", async () => {
  const { card } = await opened();
  fireEvent.dragEnter(card("Start from your data"), { dataTransfer: { types: ["Files"] } });
  expect(within(card("Start from your data")).getByText("Drop to find it in your data folders")).toBeTruthy();
  fireEvent.dragEnter(card("Open a pipeline file"), { dataTransfer: { types: ["Files"] } });
  expect(within(card("Open a pipeline file")).getByText("Drop to open this pipeline")).toBeTruthy();
});

it("the pipeline way takes one .yml and says plainly what else it was handed", async () => {
  const { card } = await opened();
  const pipeline = () => card("Open a pipeline file");
  fireEvent.drop(pipeline(), { dataTransfer: dropOf([fileEntry(pdf)]) });
  expect(await within(pipeline()).findByRole("alert")).toHaveTextContent("report.pdf is not a pipeline file. It should end in .yml.");
  fireEvent.drop(pipeline(), { dataTransfer: dropOf([folderEntry("liver", [fileEntry(reads)])]) });
  expect(await within(pipeline()).findByRole("alert")).toHaveTextContent("Drop a folder on Start from your data.");
  fireEvent.drop(pipeline(), { dataTransfer: dropOf([fileEntry(yml), fileEntry(new File(["x"], "b.yml"))]) });
  expect(await within(pipeline()).findByRole("alert")).toHaveTextContent("Drop one pipeline file at a time.");
  expect(asked.some((a) => a.url.endsWith("/import"))).toBe(false);
  fireEvent.drop(pipeline(), { dataTransfer: dropOf([fileEntry(yml)]) });
  await waitFor(() => expect(asked.find((a) => a.url.endsWith("/pipeline/drafts/import"))?.body)
    .toEqual({ text: "schema_version: 11\n", name: "" }));
});

it("choosing a file that is not a pipeline says so, as a drop does", async () => {
  const { card } = await opened();
  fireEvent.change(within(card("Open a pipeline file")).getByLabelText("Pipeline file"), { target: { files: [pdf] } });
  expect(await within(card("Open a pipeline file")).findByRole("alert")).toHaveTextContent("report.pdf is not a pipeline file");
});

it("a pipeline file dropped on the data way is pointed to the other way", async () => {
  const { card } = await opened();
  fireEvent.drop(card("Start from your data"), { dataTransfer: dropOf([fileEntry(yml)]) });
  expect(await within(card("Start from your data")).findByRole("alert"))
    .toHaveTextContent("That looks like a pipeline file. Drop it on Open a pipeline file.");
});

it("a dropped folder is looked up by name and size, and the analysis starts with it ticked", async () => {
  located = { items: [{ name: "liver", kind: "folder", folders: ["/data/liver"] }], complete: true };
  const { router, card } = await opened();
  fireEvent.drop(card("Start from your data"), { dataTransfer: dropOf([folderEntry("liver", [fileEntry(reads)])]) });
  await waitFor(() => expect(router.state.location.pathname).toBe("/a/new1/data"));
  expect(asked.find((a) => a.url.endsWith("/data/locate"))?.body).toEqual({ items: [
    { kind: "folder", name: "liver", files: [{ path: "L01_R1.fastq.gz", size: reads.size }] }] });
  expect(asked.find((a) => a.url.endsWith("/data/new1/folders"))).toMatchObject({ method: "PUT", body: { folders: ["/data/liver"] } });
});

it("a folder the data folders do not hold is named, and nothing starts", async () => {
  located = { items: [{ name: "liver", kind: "folder", folders: [] }], complete: true };
  const { card } = await opened();
  fireEvent.drop(card("Start from your data"), { dataTransfer: dropOf([folderEntry("liver", [fileEntry(reads)])]) });
  expect(await within(card("Start from your data")).findByRole("alert"))
    .toHaveTextContent("Comeni cannot find liver in its data folders. It reads files only there.");
  expect(asked.some((a) => a.url.endsWith("/pipeline/drafts"))).toBe(false);
});

it("a name two folders share is asked about, and the one chosen is ticked", async () => {
  located = { items: [{ name: "liver", kind: "folder", folders: ["/data/a/liver", "/data/b/liver"] }], complete: true };
  const { router, card } = await opened();
  fireEvent.drop(card("Start from your data"), { dataTransfer: dropOf([folderEntry("liver", [fileEntry(reads)])]) });
  fireEvent.click(await within(card("Start from your data")).findByRole("button", { name: "/data/b/liver" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/a/new1/data"));
  expect(asked.find((a) => a.url.endsWith("/data/new1/folders"))?.body).toEqual({ folders: ["/data/b/liver"] });
});

it("?new=1 opens New analysis, once", async () => {
  const router = createMemoryRouter([{ path: "/", element: <NewAnalysis look="header" /> }], { initialEntries: ["/?new=1"] });
  render(<QueryClientProvider client={new QueryClient()}><RouterProvider router={router} /></QueryClientProvider>);
  expect(await screen.findByRole("dialog")).toBeTruthy();
  await waitFor(() => expect(router.state.location.search).toBe(""));
});
