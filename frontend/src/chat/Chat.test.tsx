import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AuthoringTurn } from "../api/types";
import { Chat } from "./Chat";
import type { AgentEvent } from "./events";
import { call, card, ended, reset, result, said, text } from "./testEvents";

const AT = "2026-12-08T10:00:00Z";
const person = (seq: number, words: string): AuthoringTurn =>
  ({ seq, role: "person", state: "answered", text: words, base_revision: 0, at: AT });
const agent = (seq: number, state: AuthoringTurn["state"]): AuthoringTurn =>
  ({ seq, role: "assistant", state, text: "", base_revision: 0, at: AT });

function draw(turns: AuthoringTurn[], events: AgentEvent[], extra: Partial<Parameters<typeof Chat>[0]> = {}) {
  const props = { onRetry: vi.fn(), onStep: vi.fn() };
  const view = render(
    <MemoryRouter>
      <Chat turns={turns} events={events} streaming={{}} sending={[]} {...props} {...extra} />
    </MemoryRouter>);
  return { ...view, ...props };
}

beforeEach(reset);

describe("the chat", () => {
  it("puts the person's words in a box and the agent's as plain text", () => {
    draw([person(1, "gene counts"), agent(2, "answered")],
      [said(1, "gene counts"), text(2, "I chose STAR."), ended(2, "answered")]);
    expect(screen.getByTestId("person-message")).toHaveTextContent("gene counts");
    expect(screen.getByText("I chose STAR.").closest("[data-testid='person-message']")).toBeNull();
  });

  it("grows the reply as the model writes it", () => {
    const turns = [person(1, "hi"), agent(2, "pending")];
    const { rerender } = draw(turns, [said(1, "hi")], { streaming: { 2: "Hel" } });
    expect(screen.getByText("Hel")).toBeVisible();
    rerender(
      <MemoryRouter>
        <Chat turns={turns} events={[said(1, "hi")]} streaming={{ 2: "Hello there" }} sending={[]}
              onRetry={vi.fn()} />
      </MemoryRouter>);
    expect(screen.getByText("Hello there")).toBeVisible();
  });

  it("shows each step while the turn runs, the running one live, then folds them into one line", () => {
    const running: AgentEvent[] = [said(1, "counts"), call(2, "read_goal", "a"), result(2, "read_goal", "a"),
      call(2, "resolve", "b")];
    const { rerender } = draw([person(1, "counts"), agent(2, "pending")], running);
    expect(screen.getByText("did read_goal")).toBeVisible();
    expect(screen.getByText(/doing resolve/)).toBeVisible();

    const done = [...running, result(2, "resolve", "b"), text(2, "Built."), ended(2, "answered", 72)];
    rerender(
      <MemoryRouter>
        <Chat turns={[person(1, "counts"), agent(2, "answered")]} events={done} streaming={{}}
              sending={[]} onRetry={vi.fn()} />
      </MemoryRouter>);
    const line = screen.getByRole("button", { name: /Looked at the pipeline, built the pipeline/ });
    expect(screen.queryByText("did read_goal")).toBeNull();
    fireEvent.click(line);
    expect(screen.getByText("did read_goal")).toBeVisible();
    expect(screen.getByText("Worked for 1m 12s")).toBeVisible();
  });

  it("says Thinking while the model answers and nothing is running", () => {
    draw([person(1, "hi"), agent(2, "pending")], [said(1, "hi")]);
    expect(screen.getByText(/Thinking/)).toBeVisible();
  });

  it("marks a failed step on the line, and an AI change and the step it touched inside it", () => {
    const { onStep } = draw([person(1, "x"), agent(2, "answered")], [said(1, "x"),
      call(2, "set_value", "a", { name: "threads", value: 8 }), result(2, "set_value", "a", true, { node: "star_align" }),
      call(2, "read_step", "b"), result(2, "read_step", "b", false),
      text(2, "Set."), ended(2, "answered")]);
    const line = screen.getByRole("button", { name: /Set a value, read a step/ });
    expect(line).toHaveTextContent("1 failed");
    fireEvent.click(line);
    const steps = screen.getByRole("list", { name: "steps" });
    expect(within(steps).getByText("AI")).toBeVisible();
    fireEvent.click(within(steps).getByRole("button", { name: "STAR_ALIGN" }));
    expect(onStep).toHaveBeenCalledWith("star_align");
  });

  it("links an answer to the steps its tools touched", () => {
    const { onStep } = draw([person(1, "x"), agent(2, "answered")], [said(1, "x"),
      call(2, "read_step", "a"), result(2, "read_step", "a", true, { node: "star_align" }),
      text(2, "It aligns."), ended(2, "answered")]);
    const used = screen.getByRole("group", { name: "what this answer used" });
    fireEvent.click(within(used).getByRole("button", { name: "STAR_ALIGN" }));
    expect(onStep).toHaveBeenCalledWith("star_align");
  });

  it("draws the agent's question in the thread as what was asked", () => {
    const question = card(2, "question", { kind: "asked", id: "q1", question: "Paired?", shape: "yes_no",
      options: [], unit: "", type_id: null });
    draw([person(1, "x"), agent(2, "answered")],
      [said(1, "x"), call(2, "ask", "q"), result(2, "ask", "q"), question, ended(2, "asked")]);
    expect(screen.getByText("Asked: Paired?")).toBeVisible();
    expect(screen.queryByRole("button", { name: "Yes" })).toBeNull();
  });

  it("draws a failed turn as a card with what went wrong and Retry", () => {
    const { onRetry } = draw([person(1, "x"), agent(2, "failed")],
      [said(1, "x"), ended(2, "failed", 0, "MA0007", "The AI did not answer. Try again.")]);
    const card = screen.getByRole("group", { name: "The agent stopped" });
    expect(within(card).getByRole("alert")).toHaveTextContent("The AI did not answer");
    fireEvent.click(within(card).getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledWith(2);
  });

  it("sends a turn that failed for want of a model to Settings, not to Retry", () => {
    draw([person(1, "x"), agent(2, "failed")],
      [said(1, "x"), ended(2, "failed", 0, "MI0106", "No model is configured, so the builder cannot answer.")]);
    const card = screen.getByRole("group", { name: "The agent stopped" });
    expect(within(card).getByRole("link", { name: "Open Settings" })).toHaveAttribute("href", "/settings");
    expect(within(card).queryByRole("button", { name: "Retry" })).toBeNull();
  });

  it("says why a turn stopped at its limit", () => {
    draw([person(1, "x"), agent(2, "answered")], [said(1, "x"), ended(2, "limit")]);
    expect(screen.getByText(/I stopped here/)).toBeVisible();
  });

  it("draws messages sent and not yet recorded at once", () => {
    draw([], [], { sending: ["and trim first"] });
    expect(screen.getByTestId("person-message")).toHaveTextContent("and trim first");
  });
});

describe("a compaction", () => {
  it("is a quiet line saying the context was summarised, with tokens before and after", () => {
    const compacted: AgentEvent = { seq: 90, at: null, kind: "compaction", turn: 4, summary: "x", first: 0, last: 3,
      before: 160_000, after: 412 };
    draw([person(3, "/compact"), agent(4, "answered")], [said(3, "/compact"), compacted, ended(4, "answered")]);
    expect(screen.getByText("Context compacted · 160k → 412 tokens")).toBeVisible();
  });
});

describe("a change held in Ask first", () => {
  it("reads as waiting for your OK, not as done", () => {
    const waitingTurn: AuthoringTurn = { seq: 2, role: "assistant", state: "waiting", text: "", base_revision: 0, at: AT };
    draw([person(1, "x"), waitingTurn], [said(1, "x"), call(2, "read_goal", "r"), result(2, "read_goal", "r"),
      call(2, "choose_tool", "c"), ended(2, "answered")]);
    const line = screen.getByRole("button", { name: /Looked at the pipeline, waiting for your OK on a change/ });
    expect(line).not.toHaveTextContent("Chose a tool");
    fireEvent.click(line);
    expect(screen.getByText(/did choose_tool/).closest("li")).toHaveTextContent("waits for your OK");
  });
});
