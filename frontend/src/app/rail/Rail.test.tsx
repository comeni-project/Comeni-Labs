import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState, type ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

import { RegistryTabs } from "../../registry/RegistryTabs";
import { AnalysisSlot } from "./AnalysisSlot";
import { Rail } from "./Rail";
import { RailControls, RailProvider, RailSlot } from "./RailContext";

const forge = vi.hoisted(() => ({ on: true }));

vi.mock("../../api/client", () => ({
  get: vi.fn(async (path: string) =>
    path === "/health/forge" ? { on: forge.on }
      : path.startsWith("/pipeline/drafts/")
        ? { id: "d1", name: "Liver RNA-seq counts" }
        : { drafts: [{ id: "d1", name: "Liver RNA-seq counts" }] }),
}));

function at(path: string, page: ReactNode = null) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <RailProvider>
          <Rail />
          {page}
        </RailProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const rail = () => screen.getByRole("navigation", { name: "Comeni" });

afterEach(() => localStorage.clear());

describe("the rail", () => {
  it("the rail's top holds no New analysis: it lives with the list and the switcher", () => {
    at("/");
    expect(within(rail()).queryByRole("button", { name: "New analysis" })).toBeNull();
  });

  it("inside an analysis, a + beside the switcher opens the ways to start another", async () => {
    at("/a/d1/data", <RailSlot><AnalysisSlot draftId="d1" page="data" /></RailSlot>);
    fireEvent.click(await within(rail()).findByRole("button", { name: "New analysis" }));
    const start = await screen.findByRole("dialog", { name: "New analysis" });
    for (const way of ["Describe it", "Start from your data", "Open a pipeline file"]) {
      expect(within(start).getByRole("heading", { name: way })).toBeTruthy();
    }
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "New analysis" })).toBeNull());
  });

  it("places are Home, Forge, Registry, the Forge only when it is switched on", async () => {
    at("/");
    const places = within(rail()).getByRole("list", { name: "Places" });
    await waitFor(() => expect(within(places).getAllByRole("link").map((a) => a.textContent))
      .toEqual(["Home", "Forge", "Registry"]));
  });

  it('away from Home with no analysis open, the slot shows "Open an analysis…"', () => {
    at("/registry");
    expect(within(rail()).getByText("Open an analysis…")).toBeTruthy();
  });

  it("on Home, where the list is, the slot shows no prompt", () => {
    at("/");
    expect(within(rail()).queryByText("Open an analysis…")).toBeNull();
  });

  it("inside an analysis the active page's sub-pages are indented under it", async () => {
    // Data itself is the samples (board 2026-11-16): its sub-pages are Folders (walk 2026-11-17),
    // References and All files.
    at("/a/d1/data/references", <RailSlot><AnalysisSlot draftId="d1" page="data" /></RailSlot>);
    expect(within(rail()).queryByText("Open an analysis…")).toBeNull();
    const data = within(rail()).getByRole("list", { name: "Data pages" });
    expect(within(data).getAllByRole("link").map((a) => a.getAttribute("aria-label"))).toEqual(
      ["Folders", "References", "All files"]);
    expect(within(data).getByRole("link", { name: "References" }).getAttribute("aria-current")).toBe("page");
    expect(within(rail()).getByRole("link", { name: /Build/ })).toBeTruthy();
    expect(within(rail()).getByRole("link", { name: /Run/ })).toBeTruthy();
    expect(await within(rail()).findByText("Liver RNA-seq counts")).toBeTruthy();
  });

  it("controls render under a divider with their label", () => {
    at("/", <RailControls label="Folders"><p>tree</p></RailControls>);
    const group = within(rail()).getByRole("group", { name: "Folders" });
    expect(within(group).getByText("tree")).toBeTruthy();
    expect(group.previousElementSibling?.getAttribute("role")).toBe("separator");
  });

  it("the bottom row is Settings, theme, Local", () => {
    at("/");
    const foot = within(rail()).getByRole("group", { name: "This computer" });
    expect(within(foot).getByRole("link", { name: "Settings" }).getAttribute("href")).toBe("/settings");
    expect(within(foot).getByRole("button", { name: /theme/i })).toBeTruthy();
    expect(within(foot).getByText("Local")).toBeTruthy();
  });

  it("collapsed rail hides labels and sub-pages", () => {
    at("/a/d1/data", <RailSlot><AnalysisSlot draftId="d1" page="data" /></RailSlot>);
    fireEvent.click(within(rail()).getByRole("button", { name: "Collapse sidebar" }));
    expect(within(rail()).queryByRole("list", { name: "Data pages" })).toBeNull();
    expect(within(rail()).getByRole("link", { name: "Home" }).textContent).toBe("");
    expect(within(rail()).getByRole("button", { name: "Expand sidebar" })).toBeTruthy();
  });

  it("the logo heads the rail: the wordmark open, the lens alone collapsed", () => {
    at("/");
    const home = within(rail()).getByRole("link", { name: "Comeni Labs home" });
    expect(home.querySelector("svg[aria-label='comeni/labs']")).toBeTruthy();
    fireEvent.click(within(rail()).getByRole("button", { name: "Collapse sidebar" }));
    const lens = within(rail()).getByRole("link", { name: "Comeni Labs home" });
    expect(lens.querySelector("svg[aria-label='comeni/labs']")).toBeNull();
    expect(lens.querySelector("svg")).toBeTruthy();
  });

  it("on a phone starts as icons, and opens over the page", () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query.includes("max-width"), addEventListener: () => {}, removeEventListener: () => {},
    }));
    at("/a/d1/data", <RailSlot><AnalysisSlot draftId="d1" page="data" /></RailSlot>);
    expect(within(rail()).queryByRole("list", { name: "Data pages" })).toBeNull();
    fireEvent.click(within(rail()).getByRole("button", { name: "Expand sidebar" }));
    expect(within(rail()).getByRole("list", { name: "Data pages" })).toBeTruthy();
    expect(rail().className).toContain("fixed");
    vi.unstubAllGlobals();
  });
});

it("keeps the page's controls mounted while the rail is collapsed", () => {
  function Counter() {
    const [n, setN] = useState(0);
    return <button type="button" onClick={() => setN(n + 1)}>count {n}</button>;
  }
  at("/", <RailControls label="Folders"><Counter /></RailControls>);
  fireEvent.click(within(rail()).getByRole("button", { name: "count 0" }));
  fireEvent.click(within(rail()).getByRole("button", { name: "Collapse sidebar" }));
  fireEvent.click(within(rail()).getByRole("button", { name: "Expand sidebar" }));
  expect(within(rail()).getByRole("button", { name: "count 1" })).toBeTruthy();
});

it("with the forge off, Registry has no Releases page", async () => {
  forge.on = false;
  at("/registry", <RegistryTabs />);
  const pages = await screen.findByRole("list", { name: "Registry pages" });
  await new Promise((r) => setTimeout(r, 20));
  expect(within(pages).getAllByRole("link").map((a) => a.getAttribute("aria-label"))).toEqual(["Tools", "Vocabulary", "Measurers", "Versions"]);
  forge.on = true;
});

it("with the forge on, Registry lists its Releases page", async () => {
  at("/registry", <RegistryTabs />);
  const pages = await screen.findByRole("list", { name: "Registry pages" });
  await waitFor(() => expect(within(pages).getAllByRole("link").map((a) => a.getAttribute("aria-label")))
    .toEqual(["Tools", "Vocabulary", "Measurers", "Versions", "Releases"]));
});
