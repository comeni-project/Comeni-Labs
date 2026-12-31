import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { Help } from "./Help";

const HELP = "How often the assistant stops to ask you something while it builds.";
const THEN = "this changes how often you are asked, not what gets built.";

/** The (?) beside a setting (issue 697, board V3). */
describe("the (?) card", () => {
  it("opens on hover and says what the setting is, what changing it does, and the default", async () => {
    render(<Help label="Pacing" description={HELP} consequence={THEN} defaultWords="Ask each time" />);
    expect(screen.queryByRole("tooltip")).toBeNull();
    await userEvent.hover(screen.getByRole("button", { name: "About Pacing" }));
    const card = screen.getByRole("tooltip");
    expect(card.textContent).toContain(HELP);
    expect(card.textContent).toContain(`If you change it: ${THEN}`);
    expect(card.textContent).toContain("Default: Ask each time");
    await userEvent.unhover(screen.getByRole("button", { name: "About Pacing" }));
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("opens on keyboard focus, is described to a screen reader, and closes on Escape", async () => {
    render(<Help label="Pacing" description={HELP} />);
    await userEvent.tab();
    const button = screen.getByRole("button", { name: "About Pacing" });
    expect(document.activeElement).toBe(button);
    const card = screen.getByRole("tooltip");
    expect(button.getAttribute("aria-describedby")).toBe(card.id);
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("opens on a tap, where there is no hover", () => {
    render(<Help label="Pacing" description={HELP} />);
    fireEvent.click(screen.getByRole("button", { name: "About Pacing" }));
    expect(screen.getByRole("tooltip").textContent).toContain(HELP);
  });

  it("says why when the setting is greyed out", async () => {
    render(<Help label="Pacing" description={HELP} reason="Fixed when Comeni was set up (COMENI_BUILD_PACING), so it is not changed here." />);
    await userEvent.hover(screen.getByRole("button", { name: "About Pacing" }));
    expect(screen.getByText(/Why it is greyed out/)).toBeTruthy();
    expect(screen.getByText(/COMENI_BUILD_PACING/)).toBeTruthy();
  });

  it("does not call an unlocked note a reason for greying", async () => {
    // Review I-4: a secret that can no longer be opened is not set, unlocked, with a note.
    render(<Help label="Key" description={HELP} reason="Needs something first: enter it again." locked={false} />);
    await userEvent.hover(screen.getByRole("button", { name: "About Key" }));
    expect(screen.queryByText(/Why it is greyed out/)).toBeNull();
    expect(screen.getByText(/enter it again/)).toBeTruthy();
  });

  it("opens inside the row, never wider than it", async () => {
    // Review I-5: anchored to the row, so it cannot run past a 390px screen.
    render(<div className="relative"><Help label="Pacing" description={HELP} /></div>);
    await userEvent.hover(screen.getByRole("button", { name: "About Pacing" }));
    const card = screen.getByRole("tooltip");
    expect(card.className).toMatch(/\bleft-0\b/);
    expect(card.className).toMatch(/\bmax-w-\[min\(360px,100%\)\]/);
    expect(card.parentElement?.className ?? "").not.toMatch(/\brelative\b/);
  });
});
