import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SettingRow } from "./SettingRow";
import type { Entry } from "./usePreferences";

const HELP = "How the build walks you through its steps, one at a time.";
/** What the server derives when a setting declares no control (`DRAWN_AS` in comeni-core). */
const DRAWN: Record<string, string> = { choice: "segmented", readonly: "report", collection: "collection" };

function entry(over: Record<string, unknown> = {}, shown: Record<string, unknown> = {}): Entry {
  return {
    setting: {
      key: "building.pacing", label: "Pacing", description: HELP, kind: "choice", default: "ask",
      env: null, options: [{ value: "together", label: "Together" }, { value: "ask", label: "Ask" }],
      minimum: null, maximum: null, unavailable: null, where: "installation",
      control: DRAWN[String(over.kind ?? "choice")] ?? over.kind, ...over,
    },
    shown: { value: "ask", source: "default", locked: false, reason: null, set: null, last4: null, ...shown },
  } as unknown as Entry;
}

describe("a setting row", () => {
  it("draws a choice and writes the option picked", async () => {
    const onWrite = vi.fn();
    render(<SettingRow entry={entry()} onWrite={onWrite} />);
    await userEvent.click(screen.getByLabelText("Together"));
    expect(onWrite).toHaveBeenCalledWith("together");
    // A value nobody changed carries no badge: status shows only when it says something (#695).
    expect(screen.queryByText("Default")).toBeNull();
    expect(screen.queryByText("Changed")).toBeNull();
  });

  it("marks a changed value and resets it to the default", async () => {
    const onWrite = vi.fn();
    render(<SettingRow entry={entry({}, { value: "together", source: "installation" })} onWrite={onWrite} />);
    expect(screen.getByText("Changed")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Reset Pacing" }));
    expect(onWrite).toHaveBeenCalledWith("ask");
  });

  it("draws each setting with the control it declares, from the registry", () => {
    render(<SettingRow entry={entry({ control: "cards", options: [
      { value: "together", label: "Step by step", description: "Checks with you at every step." },
      { value: "ask", label: "Ask each time", description: "You choose at the start of every build." },
    ] })} onWrite={vi.fn()} />);
    expect(screen.getByRole("radio", { name: /Step by step/ })).toBeTruthy();
    expect(screen.getByText("Checks with you at every step.")).toBeTruthy();
  });

  it("puts a sentence's select inside the sentence", async () => {
    const onWrite = vi.fn();
    render(<SettingRow entry={entry({ control: "sentence", label: "Mark a run as lost if it sends no updates for",
      options: [{ value: "30", label: "30 minutes" }, { value: "60", label: "1 hour" }], default: "30" },
      { value: "30" })} onWrite={onWrite} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Mark a run as lost if it sends no updates for" }), "60");
    expect(onWrite).toHaveBeenCalledWith("60");
  });

  it("greys a locked row, marks it, and says why in its ⓘ", async () => {
    const reason = { kind: "pinned", env: "COMENI_BUILD_PACING", says: "Fixed when Comeni was set up (COMENI_BUILD_PACING), so it is not changed here." };
    render(<SettingRow entry={entry({}, { locked: true, source: "environment", reason })} onWrite={vi.fn()} />);
    expect((screen.getByLabelText("Together") as HTMLInputElement).disabled).toBe(true);
    expect(screen.getByLabelText("Locked")).toBeTruthy();
    expect(screen.getByText("Fixed at setup")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "About Pacing" }));
    expect(screen.getByText(/so it is not changed here/)).toBeTruthy();
  });

  it("draws a designed option greyed, with why", () => {
    render(<SettingRow entry={entry({ options: [
      { value: "together", label: "Together", designed: null },
      { value: "ask", label: "Ask", designed: null },
      { value: "sealed", label: "Sealed", designed: "designed, not built (issue 71)" },
    ] })} onWrite={vi.fn()} />);
    expect((screen.getByLabelText("Sealed") as HTMLInputElement).disabled).toBe(true);
    expect((screen.getByLabelText("Ask") as HTMLInputElement).disabled).toBe(false);
    expect(screen.getByText(/Sealed: designed, not built \(issue 71\)/)).toBeTruthy();
  });

  it("marks a designed setting as not built", () => {
    const reason = { kind: "designed", where: "arrives with the consultant build", says: "Designed, not built yet: arrives with the consultant build." };
    render(<SettingRow entry={entry({}, { locked: true, reason })} onWrite={vi.fn()} />);
    expect(screen.getByText("Not built")).toBeTruthy();
  });

  it("draws a toggle", async () => {
    const onWrite = vi.fn();
    render(<SettingRow entry={entry({ kind: "toggle", options: [], default: false }, { value: false })} onWrite={onWrite} />);
    await userEvent.click(screen.getByRole("checkbox", { name: "Pacing" }));
    expect(onWrite).toHaveBeenCalledWith(true);
  });

  it("draws a number and writes it on blur", async () => {
    const onWrite = vi.fn();
    render(<SettingRow entry={entry({ kind: "number", options: [], default: 30 }, { value: 30 })} onWrite={onWrite} />);
    const box = screen.getByRole("spinbutton", { name: "Pacing" });
    await userEvent.clear(box);
    await userEvent.type(box, "45");
    await userEvent.tab();
    expect(onWrite).toHaveBeenCalledWith(45);
  });

  it("shows a set secret by its last four and never asks for it back", async () => {
    const onWrite = vi.fn();
    render(<SettingRow entry={entry({ kind: "secret", options: [], default: null }, { value: null, set: true, last4: "1234" })} onWrite={onWrite} />);
    expect(screen.getByText(/ending 1234/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Replace" }));
    await userEvent.type(screen.getByLabelText("Pacing"), "sk-new-5678");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onWrite).toHaveBeenCalledWith("sk-new-5678", expect.any(Function));
  });

  it("draws a control it does not know as read-only text", () => {
    render(<SettingRow entry={entry({ kind: "hologram", control: "hologram", options: [] }, { value: "shimmer" })} onWrite={vi.fn()} />);
    expect(screen.getByText("shimmer")).toBeTruthy();
    expect(screen.queryByRole("radio")).toBeNull();
  });

  it("shows a refusal under the row", () => {
    render(<SettingRow entry={entry()} onWrite={vi.fn()} refusal="MI0302: building.pacing: 'x' is not one of together, ask" />);
    expect(screen.getByText(/MI0302: building.pacing/)).toBeTruthy();
  });

  it("shows the server's value after it changes, not a stale draft", () => {
    // Review I-2: typed 8, `.env` pinned 4, the save was refused and the menu reloaded.
    const number = { kind: "number", options: [], default: 30 };
    const { rerender } = render(<SettingRow entry={entry(number, { value: 8 })} onWrite={vi.fn()} />);
    rerender(<SettingRow entry={entry(number, { value: 4, locked: true })} onWrite={vi.fn()} />);
    expect((screen.getByRole("spinbutton", { name: "Pacing" }) as HTMLInputElement).value).toBe("4");
  });

  it("keeps the secret editor open until the save succeeds", async () => {
    // Review I-3: a refused save must not leave the row claiming the secret is set.
    const onWrite = vi.fn();  // never calls `done`: the save was refused
    render(<SettingRow entry={entry({ kind: "secret", options: [], default: null }, { value: null, set: false })} onWrite={onWrite} />);
    await userEvent.type(screen.getByLabelText("Pacing"), "sk-new-5678");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(onWrite).toHaveBeenCalled();
    expect(screen.getByLabelText("Pacing")).toBeTruthy();
    expect(screen.queryByText(/^Set/)).toBeNull();
  });

  it("says just Set when there is no last four", () => {
    render(<SettingRow entry={entry({ kind: "secret", options: [], default: null }, { value: null, set: true, last4: null })} onWrite={vi.fn()} />);
    expect(screen.getByText(/^Set$/)).toBeTruthy();
  });

  it("follows the server when a secret it showed as set becomes unreadable", () => {
    const secret = { kind: "secret", options: [], default: null };
    const { rerender } = render(<SettingRow entry={entry(secret, { value: null, set: true, last4: "1234" })} onWrite={vi.fn()} />);
    rerender(<SettingRow entry={entry(secret, { value: null, set: false, last4: null })} onWrite={vi.fn()} />);
    expect(screen.queryByText(/ending 1234/)).toBeNull();
    expect(screen.getByLabelText("Pacing")).toBeTruthy();
  });

  it("shows a reported value without a badge or a lock: it is not a setting anyone fixed", () => {
    render(<SettingRow entry={entry({ kind: "readonly", control: "report", options: [] }, { value: "docker", source: "reported", locked: true })} onWrite={vi.fn()} />);
    expect(screen.getByText("docker")).toBeTruthy();
    expect(screen.queryByText("Reported")).toBeNull();
    expect(screen.queryByLabelText("Locked")).toBeNull();
  });

  it("calls a stored value that equals the default what it is: the default", () => {
    // A purpose set back to *same as the default* is stored as null, and is the default.
    render(<SettingRow entry={entry({ kind: "model", options: [], default: null, of: "x" }, { value: null, source: "installation" })} onWrite={vi.fn()} />);
    expect(screen.queryByText("Changed")).toBeNull();
  });
});


it("says the default in the (?) card, in the control's own words (issue 697)", async () => {
  render(<SettingRow entry={entry({ consequence: "this changes how often you are asked." }, { value: "together", source: "installation" })} onWrite={vi.fn()} />);
  await userEvent.hover(screen.getByRole("button", { name: "About Pacing" }));
  expect(screen.getByRole("tooltip").textContent).toContain("Default: Ask");
});

it("shows the server's note under the control: where a task's text goes (issue 698)", () => {
  render(<SettingRow entry={entry({}, { note: "stays on this computer or your network" })} onWrite={vi.fn()} />);
  expect(screen.getByText("stays on this computer or your network")).toBeTruthy();
});

it("draws a limit as a bar on the time axis, set by clicking a point (issue 700)", async () => {
  const onWrite = vi.fn();
  const AXIS = [["0", "End of run", "deleted when the run ends"], ["7", "7 days", "deleted after 7 days"],
                ["30", "30 days", "deleted after 30 days"], ["keep", "Forever", "kept until you delete it"]];
  render(<SettingRow entry={entry({ control: "timeline", label: "AI responses", default: "30",
    options: AXIS.map(([value, label, description]) => ({ value, label, description,
      designed: value === "0" ? "only for the temporary files a run leaves behind" : null })) },
    { value: "7" })} onWrite={onWrite} />);
  expect(screen.getByRole("radiogroup", { name: "AI responses" })).toBeTruthy();
  expect(screen.getAllByRole("radio")).toHaveLength(4);
  expect((screen.getByRole("radio", { name: /End of run/ }) as HTMLInputElement).disabled).toBe(true);
  expect(screen.getByText("Deleted after 7 days")).toBeTruthy();
  await userEvent.click(screen.getByRole("radio", { name: /30 days/ }));
  expect(onWrite).toHaveBeenCalledWith("30");
});

it("says which registry release is in use and offers the server's one button (issue 701)", async () => {
  const onWrite = vi.fn();
  render(<SettingRow entry={entry({ kind: "text", control: "release", label: "Registry version", default: "latest", options: [] },
    { value: "latest", note: "Using v0.9.1, following latest.", offers: [{ label: "Stop updating", value: "v0.9.1" }] })} onWrite={onWrite} />);
  expect(screen.getByText("Using v0.9.1, following latest.")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Stop updating" }));
  expect(onWrite).toHaveBeenCalledWith("v0.9.1");
  await userEvent.click(screen.getByRole("button", { name: "Use another version" }));
  expect(screen.getByRole("textbox", { name: "Registry version" })).toBeTruthy();
});
