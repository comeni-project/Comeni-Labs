import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";

/** Run on ▾ (issue 618, board option C): the button names where the run goes; its menu says what
 *  each place does with the data; one that cannot be used stays listed with why. */

const posted = vi.hoisted(() => vi.fn());
vi.mock("../../wiener/api/client", () => ({
  get: vi.fn(),
  post: vi.fn(async (url: string, body: unknown) => {
    posted(url, body);
    if (url.includes("lab-hpc")) return { destination: "h:/scratch", in_place: 12, files: 2, bytes: 310 * 2 ** 20 };
    return { destination: "s3://lab-bucket/comeni/", in_place: 0, files: 14, bytes: 26 * 2 ** 20 };
  }),
}));

import { RunOn, WhatHappens, useChosenRunner, type Runner } from "./RunOn";

const LOCAL: Runner = { name: "local", label: "This computer", kind: "local", kind_label: "This computer", detail: "", how_it_runs: "Every step runs here.", remote: false, destination: "", summary: "20 cores", problems: [] };
const AWS: Runner = { name: "lab-aws", label: "Lab AWS", kind: "awsbatch", kind_label: "AWS Batch", detail: "AWS Batch", how_it_runs: "Nextflow runs here; each step runs on AWS Batch (eu-west-1 · queue q).", remote: true, destination: "s3://lab-bucket/comeni/",
                      summary: "eu-west-1 · queue q", checked_at: new Date().toISOString(), problems: [] };
const HPC: Runner = { name: "lab-hpc", label: "Lab HPC", kind: "ssh", kind_label: "Cluster over SSH", detail: "Slurm", how_it_runs: "Nextflow runs on ana@login and submits each step (Slurm).", remote: true, destination: "h:/scratch",
                      summary: "ana@login · Slurm", checked_at: new Date().toISOString(), problems: [] };
const BROKEN: Runner = { ...AWS, name: "old-aws", label: "Old AWS", problems: ["queue q is DISABLED"] };
const PARAMS = { reads: "/d/a.fq.gz" };

function Sheet({ runners, onRun = () => undefined }: { runners: Runner[]; onRun?: () => void }) {
  const [chosen, choose] = useChosenRunner("d1", runners, "local");
  return <>
    <RunOn runners={runners} unusable={[{ name: "lab-azure", why: ["its key cannot be read"] }]} chosen={chosen}
           onChoose={choose} onRun={onRun} disabled={false} sending={false} params={PARAMS} />
    <WhatHappens runner={runners.find((r) => r.name === chosen)} params={PARAMS} />
  </>;
}

function sheet(runners = [LOCAL, AWS, HPC, BROKEN], onRun = vi.fn()) {
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <Sheet runners={runners} onRun={onRun} />
  </QueryClientProvider></MemoryRouter>);
  return onRun;
}

beforeEach(() => { localStorage.clear(); posted.mockClear(); });

it("runs on this computer until another place is chosen, and nothing is copied there", () => {
  const onRun = sheet();
  fireEvent.click(screen.getByRole("button", { name: "Run on this computer" }));
  expect(onRun).toHaveBeenCalled();
  // Nothing to say beyond running here: no card of filler (audit finding 18, board row 05).
  expect(screen.queryByRole("heading", { name: "What happens on this computer" })).toBeNull();
  expect(screen.queryByRole("note", { name: "What is copied" })).toBeNull();
});

it("the menu says what each place does with the data, and keeps one that cannot be used with why", async () => {
  sheet();
  fireEvent.click(screen.getByRole("button", { name: "Choose where it runs" }));
  const menu = screen.getByRole("listbox", { name: "Where it runs" });
  expect(await within(menu).findByText("Reads 12 in place, copies 2 files (310 MB)")).toBeTruthy();
  expect(within(within(menu).getByRole("option", { name: /Lab AWS/ })).getByText("Copies 14 files (26 MB)")).toBeTruthy();
  const broken = within(menu).getByRole("option", { name: /Old AWS/ });
  expect(broken).toBeDisabled();
  expect(broken).toHaveTextContent("queue q is DISABLED · fix it in Settings");
  expect(within(menu).getByRole("option", { name: /lab-azure/ })).toHaveTextContent("its key cannot be read");
});

it("choosing a place renames the button, says what is copied where, and is remembered", async () => {
  sheet();
  fireEvent.click(screen.getByRole("button", { name: "Choose where it runs" }));
  fireEvent.click(screen.getByRole("option", { name: /Lab HPC/ }));
  expect(screen.getByRole("button", { name: "Run on Lab HPC" })).toBeTruthy();
  expect(screen.queryByRole("listbox")).toBeNull();
  await screen.findByText(/These 2 files/);
  expect(screen.getByRole("note", { name: "What is copied" }))
    .toHaveTextContent("These 2 files (310 MB) will be copied to h:/scratch for this run, and deleted with it.");
  expect(screen.getByText("12 files are read in place.")).toBeTruthy();
  expect(localStorage.getItem("comeni.runner.d1")).toBe("lab-hpc");
});

it("a remembered place that cannot be used now falls back to this computer", () => {
  localStorage.setItem("comeni.runner.d1", "old-aws");
  sheet();
  expect(screen.getByRole("button", { name: "Run on this computer" })).toBeTruthy();
});

it("a place that cannot read the analysis's cloud data is greyed out with why", async () => {
  const { post } = await import("../../wiener/api/client");
  vi.mocked(post).mockImplementation(async (url: string) => (url.includes("lab-hpc")
    ? { destination: "h:/s", in_place: 1, files: 0, bytes: 0, cannot: ["Lab HPC does not read cloud data yet"] }
    : { destination: "", in_place: 1, files: 0, bytes: 0, cannot: [] }) as never);
  sheet();
  fireEvent.click(screen.getByRole("button", { name: "Choose where it runs" }));
  const hpc = await screen.findByRole("option", { name: /Lab HPC/ });
  await vi.waitFor(() => expect(hpc).toBeDisabled());
  expect(hpc).toHaveTextContent("Can't read this data: Lab HPC does not read cloud data yet");
});

it("on this computer, cloud files are said to be downloaded for the run through week-long links", async () => {
  const { post } = await import("../../wiener/api/client");
  vi.mocked(post).mockImplementation(async () => ({ destination: "", in_place: 0, files: 0, bytes: 0, downloads: 2, cannot: [] }) as never);
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <WhatHappens runner={LOCAL} params={{ input: [{ sample: "S1", reads_1: "s3://lab-data/S1_R1.fq.gz" }] }} />
  </QueryClientProvider></MemoryRouter>);
  const panel = await screen.findByRole("region", { name: "What happens" });
  expect(await within(panel).findByText(/2 cloud files are downloaded into this run's work folder/)).toBeTruthy();
  expect(within(panel).getByText(/links that last 7 days/)).toBeTruthy();
});

it("says nothing for this computer when nothing is downloaded or refused", () => {
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <WhatHappens runner={LOCAL} params={null} />
  </QueryClientProvider></MemoryRouter>);
  expect(screen.queryByRole("region", { name: "What happens" })).toBeNull();
  expect(screen.queryByText(/Every step runs here/)).toBeNull();
});

it("the arrow rests when the run cannot start", () => {
  render(<MemoryRouter><QueryClientProvider client={new QueryClient()}>
    <RunOn runners={[LOCAL]} unusable={[]} chosen="local" onChoose={() => undefined} onRun={() => undefined} disabled sending={false} params={null} />
  </QueryClientProvider></MemoryRouter>);
  expect(screen.getByRole("button", { name: "Choose where it runs" }).className).not.toContain("bg-action-edge");
});
