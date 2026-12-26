import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

const post = vi.hoisted(() => vi.fn(async () => ({ state: "away" })));
vi.mock("../../wiener/api/client", () => ({ post }));

import { ResultsHome } from "./ResultsHome";

const home = (state: "away" | "home" | "incomplete", problem = "") => ({ state, problem, missing: 0, published: 4 });
const show = (h: ReturnType<typeof home>, live = false) =>
  render(<QueryClientProvider client={new QueryClient()}><ResultsHome runId="r1" home={h} live={live} /></QueryClientProvider>);

it("says nothing of results that are all here, or of a run still going", () => {
  expect(show(home("home")).container.textContent).toBe("");
  expect(show(home("away"), true).container.textContent).toBe("");
});

it("says what did not arrive, and copies them again", async () => {
  show(home("incomplete", "2 of 4 files did not arrive from login.example.org"));
  expect(screen.getByRole("alert").textContent).toContain("2 of 4 files did not arrive from login.example.org.");
  fireEvent.click(screen.getByRole("button", { name: "Copy them again" }));
  await waitFor(() => expect(post).toHaveBeenCalledWith("/api/runs/r1/results/fetch", {}));
});
