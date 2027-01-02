import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";

import { guideAddress } from "../ui/guides";
import { SetupCard } from "./SetupCard";

/** The setup card: each line ticks from the server's facts, never from a click. */

type Facts = Record<string, boolean | null>;
let answer: { facts: Facts; card_shown: boolean; tours_finished: string[] };
let puts: { url: string; body: unknown }[];

const ALL_TRUE: Facts = { data_files: true, model: true, worker: true, registry_newest: true, own_analysis: true,
                          toured_how_comeni_works: true };

beforeEach(() => {
  puts = [];
  answer = { facts: { ...ALL_TRUE, model: null, worker: false, registry_newest: false, own_analysis: false },
             card_shown: true, tours_finished: [] };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "PUT") {
      puts.push({ url, body: JSON.parse(String(init.body)) });
      // As the server does: the write changes what /onboarding answers next.
      if (url.endsWith("/settings/system.setup_card")) answer.card_shown = JSON.parse(String(init.body)).value;
      return new Response(JSON.stringify({}), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    const body = url.endsWith("/onboarding") ? answer : {};
    return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
});

function show() {
  const router = createMemoryRouter([{ path: "/", element: <SetupCard /> }], { initialEntries: ["/"] });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <RouterProvider router={router} />
  </QueryClientProvider>);
  return router;
}

it("ticks a line only when its fact is true", async () => {
  show();
  expect(await screen.findByText("2 of 6 done")).toBeTruthy();
  expect(screen.getByRole("button", { name: /Check your data folder/ }).querySelector("[data-done]")).toBeTruthy();
  expect(screen.getByRole("button", { name: /Connect an AI model/ }).querySelector("[data-done]")).toBeNull();
  expect(screen.getByRole("button", { name: /Connect an AI model/ }).textContent).toContain("2");
});

it("opens one line at a time, with Show me and Done when", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: /Check your data folder/ }));
  expect(screen.getByText("Comeni reads your samples and references from this folder. It doesn't copy them.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Show me" }).getAttribute("href")).toBe(guideAddress("data-folder", "/"));
  expect(screen.getByText("Done when the folder has at least one file.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Registry up to date/ }));
  expect(screen.queryByText("Done when the folder has at least one file.")).toBeNull();
  expect(screen.getByText("Done when you're on the newest version.")).toBeTruthy();
});

it("the card leaves once every line is done", async () => {
  answer.facts = ALL_TRUE;
  show();
  await waitFor(() => expect(fetch).toHaveBeenCalled());
  await new Promise((r) => setTimeout(r, 20));
  expect(screen.queryByRole("region", { name: "Set up Comeni" })).toBeNull();
});

it("a hidden card stays hidden", async () => {
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Hide" }));
  await waitFor(() => expect(puts).toEqual([{ url: "/api/settings/system.setup_card", body: { value: false } }]));
  await waitFor(() => expect(screen.queryByRole("region", { name: "Set up Comeni" })).toBeNull());
});

it("says nothing until the facts arrive", () => {
  show();
  expect(screen.queryByRole("region", { name: "Set up Comeni" })).toBeNull();
});

it("offers the tour, and ticks it once finished", async () => {
  answer.facts = { ...answer.facts, toured_how_comeni_works: false };
  show();
  fireEvent.click(await screen.findByRole("button", { name: /Take the tour/ }));
  expect(screen.getByRole("link", { name: "Show me" }).getAttribute("href")).toBe("/?tour=how-comeni-works&stop=1");
  expect(screen.getByText("Done when you finish it.")).toBeTruthy();
});

it("maintainer lines show only with the forge on, under For maintainers", async () => {
  let forgeOn = false;
  const real = fetch;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) =>
    url.endsWith("/health/forge")
      ? new Response(JSON.stringify({ on: forgeOn }), { status: 200, headers: { "Content-Type": "application/json" } })
      : (real as typeof fetch)(url, init)));
  answer.facts = { ...answer.facts, forge_token: null, registry_repository: true, toured_the_forge: null };
  show();
  expect(await screen.findByText("2 of 6 done")).toBeTruthy();
  expect(screen.queryByText("For maintainers")).toBeNull();
  forgeOn = true;
  cleanup();
  show();
  expect(await screen.findByText("For maintainers")).toBeTruthy();
  expect(await screen.findByText("3 of 9 done")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /Add the forge's GitHub token/ }));
  expect(screen.getByText("Done when GitHub accepts the token with write access.")).toBeTruthy();
});
