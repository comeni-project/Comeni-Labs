import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ChatPanel } from "./ChatPanel";
import { LivingNode } from "./LivingNode";
import { StepCard } from "./StepCard";
import { FAKE_SESSION, FAKE_STEPS } from "./fake";

describe("the build panel", () => {
  it("marks a step the AI chose until it is reviewed", () => {
    const node = (aiChoice: boolean) => (
      <LivingNode id="star_align" at={{ x: 0, y: 0 }} author="model" ports={[]} aiChoice={aiChoice} />);
    const { rerender } = render(node(true));
    expect(screen.getByTestId("node-ai-star_align")).toHaveTextContent(/^AI$/);
    expect(screen.getByTestId("node-ai-star_align")).toHaveAttribute("title", expect.stringMatching(/not reviewed/));
    rerender(node(false));
    expect(screen.queryByTestId("node-ai-star_align")).toBeNull();

    const onReviewed = vi.fn();
    render(<StepCard node="star_align" kind="settings" onKind={vi.fn()} step={FAKE_STEPS.star_align} graph={FAKE_SESSION.graph}
                      onSetParam={vi.fn()} onEdit={vi.fn()} onClose={vi.fn()}
                      aiChoices={[{ what: "chose star_align" }]} onReviewed={onReviewed} />);
    fireEvent.click(screen.getByRole("button", { name: "Looks right" }));
    expect(onReviewed).toHaveBeenCalledWith("star_align");
  });

  it("keeps the chat height fixed: a new message does not resize the rail", () => {
    render(<ChatPanel session={FAKE_SESSION} sending={[]} composer="" onCompose={vi.fn()} onSay={vi.fn()}
                      onAnswer={vi.fn()} onRetry={vi.fn()} notices={null} />);
    const rail = screen.getByRole("region", { name: "build panel" });
    expect(rail.style.height).toBe("var(--rail-h)");
    expect(screen.getByTestId("thread-scroll").style.overflowY).toBe("auto");
  });
});
