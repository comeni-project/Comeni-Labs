import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it, vi } from "vitest";

/** Cloud storage on Data (issue 516): sources browsed through Wiener, folders ticked by URI. */

const served = vi.hoisted(() => ({ sources: [] as unknown[], unusable: [] as unknown[] }));
vi.mock("../../wiener/api/client", () => ({
  get: vi.fn(async (url: string) => {
    if (url === "/api/wiener/sources") return { sources: served.sources, unusable: served.unusable };
    const uri = decodeURIComponent(url.split("uri=")[1]);
    if (uri === "s3://lab-data/runs/") return { uri, folders: [{ name: "2026", uri: "s3://lab-data/runs/2026/" }], files: [] };
    return { uri, folders: [], files: [{ name: "L01_R1.fq.gz", uri: `${uri}L01_R1.fq.gz`, size: 2048, version: "e1" },
                                        { name: "L01_R2.fq.gz", uri: `${uri}L01_R2.fq.gz`, size: 2048, version: "e2" }] };
  }),
}));

import { CloudFolders } from "./CloudFolders";

function shown(chosen: string[] = [], onFlip = vi.fn()) {
  render(<MemoryRouter><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <CloudFolders chosen={chosen} onFlip={onFlip} />
  </QueryClientProvider></MemoryRouter>);
  return onFlip;
}

it("with nothing set up, says where cloud data is added", async () => {
  served.sources = [];
  served.unusable = [];
  shown();
  expect(await screen.findByRole("link", { name: "Settings → Running → Cloud data" })).toHaveAttribute("href", "/settings#running");
});

it("browses a source and ticks a folder with files by its URI", async () => {
  served.sources = [{ name: "lab", label: "Lab bucket", kind: "s3", kind_label: "Amazon S3", uri: "s3://lab-data/runs/", problems: [] }];
  served.unusable = [{ name: "old", why: ["bucket: invalid"] }];
  const onFlip = shown();
  fireEvent.click(await screen.findByRole("button", { name: /Lab bucket/ }));
  expect(await screen.findByText("2 files · 4.0 KB")).toBeTruthy();
  fireEvent.click(screen.getByRole("checkbox", { name: "Use 2026" }));
  expect(onFlip).toHaveBeenCalledWith("s3://lab-data/runs/2026/", 2);
  expect(screen.getByText(/can't be read: bucket: invalid/)).toBeTruthy();
});
