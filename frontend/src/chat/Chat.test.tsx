import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AuthoringTurn } from "../api/types";
import { Chat } from "./Chat";
import type { AgentEvent } from "./events";
import { call, card, ended, reset, result, said, text } from "./testEvents";

const AT = "2026-12-08T10:00:00Z";
const person = (seq: number, words: string): AuthoringTurn =>
  ({ seq, role: "person", state: "answered", text: words, blocks: [], base_revision: 0, at: AT });
const agent = (seq: number, state: AuthoringTurn["state"]): AuthoringTurn =>
  ({ seq, role: "assistant", state, text: "", blocks: [], base_revision: 0, at: AT });

function draw(turns: AuthoringTurn[], events: AgentEvent[], extra: Partial<Parameters<typeof Chat>[0]> = {}) {
  const props = { onAnswer: vi.fn(), onRetry: vi.fn(), onStep: vi.fn() };
  const view = render(
    <MemoryRouter>
      <Chat turns={turns} events={events} streaming={{}} working={false} sending={[]} {...props} {...extra} />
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
    const { rerender } = draw(turns, [said(1, "hi")], { working: true, streaming: { 2: "Hel" } });
    expect(screen.getByText("Hel")).toBeVisible();
    rerender(
      <MemoryRouter>
        <Chat turns={turns} events={[said(1, "hi")]} streaming={{ 2: "Hello there" }} working sending={[]}
              onAnswer={vi.fn()} onRetry={vi.fn()} />
      </MemoryRouter>);
    expect(screen.getByText("Hello there")).toBeVisible();
  });

  it("shows each step while the turn runs, the running one live, then folds them into one line", () => {
    const running: AgentEvent[] = [said(1, "counts"), call(2, "read_goal", "a"), result(2, "read_goal", "a"),
      call(2, "resolve", "b")];
    const { rerender } = draw([person(1, "counts"), agent(2, "pending")], running, { working: true });
    expect(screen.getByText("did read_goal")).toBeVisible();
    expect(screen.getByText(/doing resolve/)).toBeVisible();

    const done = [...running, result(2, "resolve", "b"), text(2, "Built."), ended(2, "answered", 72)];
    rerender(
      <MemoryRouter>
        <Chat turns={[person(1, "counts"), agent(2, "answered")]} events={done} streaming={{}} working={false}
              sending={[]} onAnswer={vi.fn()} onRetry={vi.fn()} />
      </MemoryRouter>);
    const line = screen.getByRole("button", { name: /Looked at the pipeline, built the pipeline/ });
    expect(screen.queryByText("did read_goal")).toBeNull();
    fireEvent.click(line);
    expect(screen.getByText("did read_goal")).toBeVisible();
    expect(screen.getByText("Worked for 1m 12s")).toBeVisible();
  });

  it("says Thinking while the model answers and nothing is running", () => {
    draw([person(1, "hi"), agent(2, "pending")], [said(1, "hi")], { working: true });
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

  it("draws the agent's question as a card, answerable only while it is the last word", () => {
    const question = card(2, "question", { kind: "asked", id: "q1", question: "Paired?", shape: "yes_no",
      options: [], unit: "", type_id: null });
    const { onAnswer } = draw([person(1, "x"), agent(2, "answered")],
      [said(1, "x"), call(2, "ask", "q"), result(2, "ask", "q"), question, ended(2, "asked")]);
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
    expect(onAnswer).toHaveBeenCalledWith("q1", true);
  });

  it("offers Retry on a failed turn, with what went wrong", () => {
    const { onRetry } = draw([person(1, "x"), agent(2, "failed")],
      [said(1, "x"), ended(2, "failed", 0, "MA0007", "The AI did not answer. Try again.")]);
    expect(screen.getByRole("alert")).toHaveTextContent("The AI did not answer");
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalledWith(2);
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
