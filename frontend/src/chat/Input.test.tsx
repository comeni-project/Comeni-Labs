import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import { ContextRing } from "./ContextRing";
import { Input, type Mentionable } from "./Input";

const MENTIONABLE: Mentionable[] = [
  { id: "star_align", label: "STAR_ALIGN", hint: "step" },
  { id: "star_align.threads", label: "threads", hint: "STAR_ALIGN setting" },
  { id: "samtools_sort", label: "SAMTOOLS_SORT", hint: "step" },
];

function Harness({ working = false, onSend = vi.fn(), onStop = vi.fn() }: {
  working?: boolean; onSend?: (text: string, mentions: string[]) => void; onStop?: () => void;
}) {
  const [value, setValue] = useState("");
  return (
    <MemoryRouter>
      <Input value={value} onChange={setValue} onSend={onSend} onStop={onStop} working={working}
             model="openai/gpt-5.5" usage={null} mentionable={MENTIONABLE} />
    </MemoryRouter>
  );
}

describe("the input", () => {
  it("teaches its shortcuts and names the model", () => {
    render(<Harness />);
    expect(screen.getByPlaceholderText(/@ to point at a step/)).toBeVisible();
    expect(screen.getByRole("link", { name: /gpt-5\.5/ })).toHaveAttribute("href", "/settings");
  });

  it("points at a step with @: a badge, sent as its id", () => {
    const onSend = vi.fn();
    render(<Harness onSend={onSend} />);
    const box = screen.getByTestId("composer");
    fireEvent.change(box, { target: { value: "why @sta" } });
    const menu = screen.getByRole("listbox", { name: "point at" });
    fireEvent.click(within(menu).getByRole("option", { name: /STAR_ALIGN step/ }));
    expect(screen.getByTestId("mention-star_align")).toHaveTextContent("STAR_ALIGN");
    expect(box).toHaveValue("why ");
    fireEvent.change(box, { target: { value: "why this aligner?" } });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("why this aligner?", ["star_align"]);
  });

  it("opens the same menu from +, and a badge can be taken off", () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole("button", { name: "Point at a step or setting" }));
    fireEvent.click(screen.getByRole("option", { name: /threads/ }));
    fireEvent.click(screen.getByRole("button", { name: "Remove threads" }));
    expect(screen.queryByTestId("mention-star_align.threads")).toBeNull();
  });

  it("offers Stop while the agent works and the box is empty, and Send once something is typed", () => {
    const onStop = vi.fn();
    render(<Harness working onStop={onStop} />);
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    expect(onStop).toHaveBeenCalled();
    fireEvent.change(screen.getByTestId("composer"), { target: { value: "and then?" } });
    expect(screen.getByRole("button", { name: "Send" })).toBeEnabled();
  });
});

describe("the context ring", () => {
  it("says how full the window is, and warns from 85%", () => {
    const { rerender } = render(<ContextRing input={12_300} window={200_000} />);
    const ring = screen.getByRole("img", { name: /context/ });
    expect(ring).toHaveAttribute("title", "12.3k / 200k tokens (6%)");
    expect(ring.dataset.warn).toBe("false");
    rerender(<ContextRing input={171_000} window={200_000} />);
    expect(screen.getByRole("img", { name: /context/ }).dataset.warn).toBe("true");
  });

  it("shows the count alone when the model's window is unknown", () => {
    render(<ContextRing input={9_000} window={null} />);
    expect(screen.getByRole("img", { name: /context/ })).toHaveAttribute("title", "9k tokens");
  });
});

describe("commands", () => {
  it("/ lists /compact, and choosing it puts it in the box to send", () => {
    const onSend = vi.fn();
    render(<Harness onSend={onSend} />);
    const box = screen.getByTestId("composer");
    fireEvent.change(box, { target: { value: "/" } });
    const menu = screen.getByRole("listbox", { name: "commands" });
    fireEvent.click(within(menu).getByRole("option", { name: /\/compact/ }));
    expect(box).toHaveValue("/compact");
    fireEvent.keyDown(box, { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("/compact", []);
  });
});

describe("the mode", () => {
  it("shows Review after by default and switches to Ask first", () => {
    const onMode = vi.fn();
    render(<MemoryRouter><Input value="" onChange={vi.fn()} onSend={vi.fn()} onStop={vi.fn()} working={false}
                                model={null} usage={null} mentionable={[]} mode="review_after" onMode={onMode} /></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: /Review after/ }));
    fireEvent.click(screen.getByRole("menuitemradio", { name: /Ask first/ }));
    expect(onMode).toHaveBeenCalledWith("ask_first");
  });
});
