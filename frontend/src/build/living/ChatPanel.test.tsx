import { fireEvent, render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";

import type { AgentEvent } from "../../chat/events";
import { ChatPanel, lastUsage } from "./ChatPanel";
import { LivingNode } from "./LivingNode";
import { StepCard } from "./StepCard";
import { FAKE_SESSION, FAKE_STEPS } from "./fake";

const withClient = (ui: ReactNode) => (
  <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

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
    render(withClient(<MemoryRouter><ChatPanel session={FAKE_SESSION} sending={[]} composer="" onCompose={vi.fn()}
                      onSay={vi.fn()} onAnswer={vi.fn()} onRetry={vi.fn()} notices={null} /></MemoryRouter>));
    const rail = screen.getByRole("region", { name: "build panel" });
    expect(rail.style.height).toBe("var(--rail-h)");
    expect(screen.getByTestId("thread-scroll").style.overflowY).toBe("auto");
  });

  it("pins the question the agent waits on above the composer, outside the thread", () => {
    const turns = FAKE_SESSION.turns.slice(0, 2);
    const events = (FAKE_SESSION.events ?? []).filter((e) => e.turn <= 1);
    const onAnswer = vi.fn();
    render(withClient(<MemoryRouter><ChatPanel session={{ ...FAKE_SESSION, turns, events, working: false }} sending={[]}
                      composer="" onCompose={vi.fn()} onSay={vi.fn()} onAnswer={onAnswer} onRetry={vi.fn()}
                      notices={null} /></MemoryRouter>));
    const waiting = screen.getByLabelText("waiting for you");
    expect(screen.getByTestId("thread-scroll")).not.toContainElement(waiting);
    fireEvent.click(within(waiting).getByRole("button", { name: "reverse-stranded" }));
    expect(onAnswer).toHaveBeenCalledWith("q-strand", "reverse-stranded");
    expect(within(screen.getByTestId("thread-scroll")).getByText("Asked: Are the reads stranded?")).toBeVisible();
  });

  it("reads the context from the last call, and from a compaction made since", () => {
    const used: AgentEvent = { seq: 5, at: null, kind: "usage", turn: 2, input: 158_000, output: 40, cached: null, window: 200_000 };
    expect(lastUsage([used])).toEqual({ input: 158_000, window: 200_000 });
    const compacted: AgentEvent = { seq: 9, at: null, kind: "compaction", turn: 4, summary: "x", first: 0, last: 3,
      before: 158_000, after: 33 };
    expect(lastUsage([used, compacted])).toEqual({ input: 33, window: 200_000 });
  });
});
