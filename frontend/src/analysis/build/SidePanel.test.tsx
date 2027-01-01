import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { SidePanel } from "./SidePanel";

function Harness() {
  const [tab, setTab] = useState<"step" | "assistant">("assistant");
  const [draft, setDraft] = useState("");
  return (
    <SidePanel tab={tab} onTab={setTab}
               step={<p>the step</p>}
               assistant={<textarea aria-label="Ask" value={draft} onChange={(e) => setDraft(e.target.value)} />} />
  );
}

describe("SidePanel", () => {
  it("step tab and assistant tab switch without losing the chat draft", () => {
    render(<Harness />);
    fireEvent.change(screen.getByRole("textbox", { name: "Ask" }), { target: { value: "why STAR?" } });
    fireEvent.click(screen.getByRole("tab", { name: "Step" }));
    expect(screen.getByText("the step")).toBeTruthy();
    expect(screen.getByRole("tabpanel", { name: "Step" })).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Assistant" }));
    expect((screen.getByRole("textbox", { name: "Ask" }) as HTMLTextAreaElement).value).toBe("why STAR?");
  });
});

describe("SidePanel without a model", () => {
  function at() {
    const router = createMemoryRouter([
      { path: "/a/d1/build", element: <SidePanel tab="step" onTab={() => undefined} needsModel step={<p>the step</p>} assistant={<p>chat</p>} /> },
      { path: "/settings", element: <p>Settings</p> },
    ], { initialEntries: ["/a/d1/build"] });
    render(<RouterProvider router={router} />);
    return router;
  }

  it("the Assistant tab says why it rests, on hover and on focus", () => {
    at();
    const tab = screen.getByRole("tab", { name: /Assistant/ });
    fireEvent.mouseEnter(tab);
    expect(screen.getByRole("tooltip").textContent).toBe("AI help needs a model. Building, editing and running work without one.");
    fireEvent.mouseLeave(tab);
    expect(screen.queryByRole("tooltip")).toBeNull();
    fireEvent.focus(tab);
    expect(screen.getByRole("tooltip")).toBeTruthy();
  });

  it("clicking the Assistant tab opens the guide to set up a model, and comes back here", async () => {
    const router = at();
    fireEvent.click(screen.getByRole("tab", { name: /Assistant/ }));
    await waitFor(() => expect(router.state.location.pathname).toBe("/settings"));
    expect(router.state.location.search).toBe("?guide=set-up-a-model&from=%2Fa%2Fd1%2Fbuild");
  });
});
