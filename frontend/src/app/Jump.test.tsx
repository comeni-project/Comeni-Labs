import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { routes } from "./router";

/** Jump to a pipeline or run (redesign part 2, #372): the lists Home reads, filtered as you type. */
const DRAFTS = [
  { id: "d1", name: "rnaseq-star", updated_at: "2026-10-18T10:00:00Z", steps: 6 },
  { id: "d2", name: "chip-peaks", updated_at: "2026-10-19T10:00:00Z", steps: 3, session: "s2" },
];
const RUNS = [
  { id: "b71e04d2aaaa", name: "star-test", phase: "running", submitted_at: "2026-10-19T09:00:00Z" },
];

function at(path: string, { runsDown = false, empty = false, draftsDown = false, runsSlow = false } = {}) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.includes("/api/runs") && runsSlow) return new Promise(() => {});
    if (/\/pipeline\/drafts(\?|$)/.test(url) && draftsDown) {
      return { ok: false, status: 500, json: async () => ({ detail: "down" }) };
    }
    if (url.includes("/api/runs") && runsDown) {
      return { ok: false, status: 502, json: async () => ({ detail: "down" }) };
    }
    // The list only: a single draft's address must not answer with the list.
    const body = /\/pipeline\/drafts(\?|$)/.test(url) ? { drafts: empty ? [] : DRAFTS, total: 0 }
      : url.includes("/api/runs") ? { runs: empty ? [] : RUNS, total: 0 }
      : url.includes("/forge/catalogue") ? { rows: url.includes("q=fastqc") ? [{ source: "nf-core", path: "fastqc", tool_version: "0.12.1", state: "imported" }] : [], total: 1 }
      : url.endsWith("/pipeline/authoring/vocabulary") ? { types: {}, names: { "qc.report": "quality-control report" } }
      : null;
    // Anything else is not this test's business: a 404 leaves the page in its error state
    // rather than half-drawn from an empty answer.
    if (body === null) return { ok: false, status: 404, json: async () => ({ detail: "not here" }) };
    return { ok: true, status: 200, json: async () => body };
  }));
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

const press = (target: Element = document.body, meta = false) =>
  fireEvent.keyDown(target, { key: "k", ctrlKey: !meta, metaKey: meta });

afterEach(() => vi.unstubAllGlobals());

describe("jump to a pipeline or run", () => {
  it.each([[false], [true]])("opens on Ctrl+K or ⌘K (meta: %s) with the field focused", async (meta) => {
    at("/build");
    press(document.body, meta);
    const dialog = await screen.findByRole("dialog", { name: "Search" });
    expect(within(dialog).getByRole("combobox")).toBe(document.activeElement);
  });

  it("opens even while you are typing in a field", async () => {
    at("/build");
    const field = document.createElement("textarea");
    document.body.appendChild(field);
    field.focus();
    press(field);
    expect(await screen.findByRole("dialog", { name: "Search" })).toBeTruthy();
    field.remove();
  });

  it("stays one dialog when the shortcut is pressed twice", async () => {
    at("/build");
    press();
    await screen.findByRole("dialog", { name: "Search" });
    press();
    expect(screen.getAllByRole("dialog", { name: "Search" })).toHaveLength(1);
  });

  it("filters as you type and opens the chosen one", async () => {
    const router = at("/build");
    press();
    const field = await screen.findByRole("combobox");
    await userEvent.type(field, "star");
    await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(2));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual([
      expect.stringContaining("rnaseq-star"), expect.stringContaining("star-test"),
    ]);
    await userEvent.keyboard("{ArrowDown}{Enter}");
    await waitFor(() => expect(router.state.location.pathname).toBe("/runs/b71e04d2aaaa"));
    expect(screen.queryByRole("dialog", { name: "Search" })).toBeNull();
  });

  it("opens a pipeline built in a conversation at its Build page (issue 390)", async () => {
    const router = at("/registry");
    press();
    await userEvent.type(await screen.findByRole("combobox"), "chip");
    await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(1));
    await userEvent.keyboard("{Enter}");
    // Every pipeline opens at its analysis's Build page; the session is opened there (#511).
    await waitFor(() => expect(router.state.location.pathname).toBe("/a/d2/build"));
  });

  it("still lists pipelines when runs cannot be read", async () => {
    at("/build", { runsDown: true });
    press();
    const dialog = await screen.findByRole("dialog", { name: "Search" });
    await waitFor(() => expect(within(dialog).getByText("Runs could not be read")).toBeTruthy());
    expect(within(dialog).getAllByRole("option").map((o) => o.textContent)).toEqual([
      expect.stringContaining("chip-peaks"), expect.stringContaining("rnaseq-star"),
    ]);
  });

  it("says there is nothing to jump to yet on a new installation", async () => {
    at("/build", { empty: true });
    press();
    expect(await screen.findByText("No saved pipelines or runs yet")).toBeTruthy();
  });

  it("says so when nothing matches", async () => {
    at("/build");
    press();
    await userEvent.type(await screen.findByRole("combobox"), "zzz");
    expect(await screen.findByText('Nothing matches "zzz"')).toBeTruthy();
  });

  it("closes on Esc and gives focus back", async () => {
    at("/registry");
    const opener = await screen.findByRole("button", { name: "Search" });
    await userEvent.click(opener);
    await screen.findByRole("dialog", { name: "Search" });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Search" })).toBeNull());
    expect(document.activeElement).toBe(opener);
  });

  it("keeps focus inside while open", async () => {
    at("/build");
    press();
    const field = await screen.findByRole("combobox");
    await userEvent.tab();
    expect(document.activeElement).toBe(field);
    await userEvent.tab({ shift: true });
    expect(document.activeElement).toBe(field);
  });

  it("gives focus back to the field you were typing in", async () => {
    at("/build");
    const field = document.createElement("textarea");
    document.body.appendChild(field);
    field.focus();
    press(field);
    await screen.findByRole("dialog", { name: "Search" });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Search" })).toBeNull());
    expect(document.activeElement).toBe(field);
    field.remove();
  });

  it("says pipelines could not be read rather than that none are saved", async () => {
    at("/build", { draftsDown: true, empty: true });
    press();
    expect(await screen.findByText("Pipelines could not be read")).toBeTruthy();
    expect(screen.queryByText("No saved pipelines or runs yet")).toBeNull();
  });

  it("does not say nothing matches while runs are still on their way", async () => {
    at("/build", { runsSlow: true });
    press();
    await userEvent.type(await screen.findByRole("combobox"), "zzz");
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByText('Nothing matches "zzz"')).toBeNull();
  });

  it("selects the first result after arrowing over an empty list", async () => {
    at("/build");
    press();
    const field = await screen.findByRole("combobox");
    await userEvent.type(field, "zzz");
    await screen.findByText('Nothing matches "zzz"');
    await userEvent.keyboard("{ArrowDown}{ArrowDown}");
    await userEvent.clear(field);
    await userEvent.type(field, "star");
    await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(2));
    expect(screen.getAllByRole("option")[0].getAttribute("aria-selected")).toBe("true");
  });
});

describe("the palette's details (issue 383)", () => {
  it("groups each list under its heading", async () => {
    at("/build");
    press();
    const pipelines = await screen.findByRole("group", { name: "Analyses" });
    expect(within(pipelines).getAllByRole("option").length).toBe(2);
    expect(screen.queryByRole("presentation")).toBeNull();
  });

  it("scrolls the active row into view", async () => {
    const scrolled = vi.fn();
    Element.prototype.scrollIntoView = scrolled;
    at("/build");
    press();
    const field = await screen.findByRole("combobox");
    await screen.findAllByRole("option");
    fireEvent.keyDown(field, { key: "ArrowDown" });
    await waitFor(() => expect(scrolled).toHaveBeenCalledWith({ block: "nearest" }));
  });

  it("does not open on Ctrl+Shift+K or Ctrl+Alt+K", async () => {
    at("/build");
    await screen.findByRole("button", { name: "Search" });
    fireEvent.keyDown(document.body, { key: "K", ctrlKey: true, shiftKey: true });
    fireEvent.keyDown(document.body, { key: "k", ctrlKey: true, altKey: true });
    expect(screen.queryByRole("dialog", { name: "Search" })).toBeNull();
  });

  it("locks the page's scroll while open, and gives it back", async () => {
    at("/build");
    press();
    const dialog = await screen.findByRole("dialog", { name: "Search" });
    expect(document.body.style.overflow).toBe("hidden");
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() => expect(document.body.style.overflow).toBe(""));
  });

  it("says Ctrl K off a Mac", async () => {
    at("/build");
    const button = await screen.findByRole("button", { name: "Search" });
    expect(button.textContent).toContain("Ctrl K");
  });
});


it("finds tools as you type, and hands the words to the Registry's search", async () => {
  const router = at("/build");
  press();
  const box = await screen.findByRole("combobox");
  fireEvent.change(box, { target: { value: "fastqc" } });
  expect(await screen.findByRole("group", { name: "Tools" })).toBeTruthy();
  fireEvent.click(screen.getByRole("link", { name: 'Search the Registry for "fastqc"' }));
  await waitFor(() => expect(router.state.location.pathname + router.state.location.search).toBe("/registry?q=fastqc"));
});
