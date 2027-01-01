import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { beforeEach, expect, it, vi } from "vitest";

import { GuideLayer } from "./GuideLayer";
import { TOURS, tourAddress } from "./tours";

/** Tours: a list of guide stops, their place in the address, drawn as coach marks. */

TOURS["test"] = {
  id: "test", title: "Test",
  stops: [
    { page: "/", target: "t1", title: "First", body: "One." },
    { page: "/a/{example}/x", target: "t2", title: "Second", body: "Two.",
      act: { target: "a2", label: "Thing" }, tryIt: "Try it: click Thing." },
    { page: "/a/{example}/run/{exampleRun}", target: "t3", title: "Third", body: "Three." },
  ],
};

let onboarding: { facts: object; card_shown: boolean; tours_finished: string[]; example: string | null };
let run: string | null;
let puts: { url: string; body: unknown }[];

beforeEach(() => {
  onboarding = { facts: {}, card_shown: true, tours_finished: [], example: "ex1" };
  run = "r1";
  puts = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const json = (b: unknown) => new Response(JSON.stringify(b), { status: 200, headers: { "Content-Type": "application/json" } });
    if (init?.method === "PUT") { puts.push({ url, body: JSON.parse(String(init.body)) }); return json({}); }
    if (url.endsWith("/onboarding")) return json(onboarding);
    if (url.includes("/runs/latest")) return json({ latest: run ? { ex1: { id: run } } : {} });
    return json({});
  }));
});

function at(path: string) {
  const page = (id: string) => <><GuideLayer /><div data-guide={id}>{id}</div><button data-guide="a2">Thing</button></>;
  const router = createMemoryRouter([
    { path: "/", element: page("t1") },
    { path: "/a/:id/x", element: page("t2") },
    { path: "/a/:id/other", element: page("t9") },
    { path: "/a/:id/run/:run", element: page("t3") },
  ], { initialEntries: [path] });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <RouterProvider router={router} />
  </QueryClientProvider>);
  return router;
}

it("a stop's address fills its page and carries the tour", () => {
  expect(tourAddress("test", 2, { example: "ex1" })).toBe("/a/ex1/x?tour=test&stop=2");
  expect(tourAddress("test", 3, { example: "ex1" })).toBeNull();
});

it("shows n of N, Skip tour, Back and Next", async () => {
  at("/a/ex1/x?tour=test&stop=2");
  const mark = await screen.findByRole("dialog", { name: "Second" });
  expect(mark.textContent).toContain("2 of 3");
  expect(screen.getByRole("button", { name: "Skip tour" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Back" })).toBeTruthy();
  expect(await screen.findByRole("button", { name: "Next" })).toBeTruthy();
  expect(mark.textContent).toContain("Try it: click Thing.");
});

it("the last stop says Finish and has no Skip tour", async () => {
  at("/a/ex1/run/r1?tour=test&stop=3");
  await screen.findByRole("dialog", { name: "Third" });
  expect(screen.getByRole("button", { name: "Finish" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Skip tour" })).toBeNull();
});

it("Next goes to the next stop's page", async () => {
  const router = at("/?tour=test&stop=1");
  fireEvent.click(await screen.findByRole("button", { name: "Next" }));
  await waitFor(() => expect(router.state.location.pathname + router.state.location.search).toBe("/a/ex1/x?tour=test&stop=2"));
});

it("a stop with act moves on when its target is clicked", async () => {
  const router = at("/a/ex1/x?tour=test&stop=2");
  await screen.findByRole("dialog", { name: "Second" });
  await screen.findByRole("button", { name: "Next" });
  fireEvent.click(screen.getByRole("button", { name: "Thing" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/a/ex1/run/r1"));
});

it("a reload keeps the stop", async () => {
  at("/a/ex1/x?tour=test&stop=2");
  expect(await screen.findByRole("dialog", { name: "Second" })).toBeTruthy();
});

it("a stop whose page cannot be filled is skipped", async () => {
  run = null;
  at("/a/ex1/x?tour=test&stop=2");
  const mark = await screen.findByRole("dialog", { name: "Second" });
  await waitFor(() => expect(mark.textContent).toContain("2 of 2"));
  expect(await screen.findByRole("button", { name: "Finish" })).toBeTruthy();
});

it("leaving the stop's page closes the tour", async () => {
  at("/a/ex1/other?tour=test&stop=2");
  await new Promise((r) => setTimeout(r, 30));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("Finish writes the tour once", async () => {
  const router = at("/a/ex1/run/r1?tour=test&stop=3");
  fireEvent.click(await screen.findByRole("button", { name: "Finish" }));
  await waitFor(() => expect(puts).toEqual([{ url: "/api/settings/system.tours_finished", body: { value: "test" } }]));
  await waitFor(() => expect(router.state.location.pathname).toBe("/"));
});

it("finishing twice keeps one entry", async () => {
  onboarding.tours_finished = ["how-comeni-works", "test"];
  at("/a/ex1/run/r1?tour=test&stop=3");
  fireEvent.click(await screen.findByRole("button", { name: "Finish" }));
  await waitFor(() => expect(puts).toEqual([{ url: "/api/settings/system.tours_finished", body: { value: "how-comeni-works,test" } }]));
});
