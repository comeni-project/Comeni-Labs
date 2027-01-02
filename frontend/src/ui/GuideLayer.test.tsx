import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { expect, it } from "vitest";

import { GuideLayer } from "./GuideLayer";
import { guideAddress } from "./guides";

function at(path: string, target = true) {
  const router = createMemoryRouter([
    { path: "/settings", element: <><GuideLayer />{target && <div data-guide="models.connections">Connections</div>}</> },
    { path: "/a/d1/build", element: <p>Build</p> },
  ], { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

it("a guide's address names its page, where to come back to, and its section", () => {
  expect(guideAddress("set-up-a-model", "/a/d1/build")).toBe("/settings?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild#models");
});

it("opens on its target: a ring, and a callout that says what to do", async () => {
  at("/settings?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild");
  const dialog = await screen.findByRole("dialog", { name: "Guide" });
  expect(dialog.textContent).toContain("Add a connection here");
  expect(dialog.textContent).toContain("subscription sign-in");
  expect(screen.getByTestId("guide-ring")).toBeTruthy();
});

it("Back returns to where you were", async () => {
  const router = at("/settings?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild");
  fireEvent.click(await screen.findByRole("button", { name: "Back to where you were" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/a/d1/build"));
});

it("Close leaves the page as it is, without the guide", async () => {
  const router = at("/settings?guide=set-up-a-model");
  fireEvent.click(await screen.findByRole("button", { name: "Close" }));
  await waitFor(() => expect(router.state.location.search).not.toContain("guide"));
  expect(screen.queryByRole("dialog", { name: "Guide" })).toBeNull();
});

it("an unknown guide shows nothing", () => {
  at("/settings?guide=nothing-like-it");
  expect(screen.queryByRole("dialog", { name: "Guide" })).toBeNull();
});

it("a guide whose target is not on the page still says what to do, without a ring", async () => {
  at("/settings?guide=set-up-a-model", false);
  expect(await screen.findByRole("dialog", { name: "Guide" })).toBeTruthy();
  expect(screen.queryByTestId("guide-ring")).toBeNull();
});

it("draws a coach mark with a pointer facing its target", async () => {
  at("/settings?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild");
  const dialog = await screen.findByRole("dialog", { name: "Guide" });
  // jsdom lays the target out at the top, so there is room below it: the pointer faces up.
  expect(dialog.querySelector("[data-side]")?.getAttribute("data-side")).toBe("up");
  expect(dialog.className).toContain("bg-coach");
});

it("opens the three new guides on their pages", () => {
  expect(guideAddress("registry-version")).toBe("/registry/versions?guide=registry-version#registry");
  expect(guideAddress("data-folder")).toBe("/settings?guide=data-folder#system");
  expect(guideAddress("where-runs-happen")).toBe("/settings?guide=where-runs-happen#running");
});

it("the coach mark sits above a window's backdrop (z-50)", async () => {
  at("/settings?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild");
  const dialog = await screen.findByRole("dialog", { name: "Guide" });
  expect(dialog.className).toMatch(/\bz-\[6\d\]/);
});
