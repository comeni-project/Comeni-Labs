import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent } from "@testing-library/react";

import type { AuthoringTurn } from "../api/types";
import { ActionArea, waitingPermission, waitingQuestion } from "./ActionArea";
import { Card } from "./Card";
import { call, card, ended, reset, result, said } from "./testEvents";

const AT = "2026-12-08T10:00:00Z";
const person = (seq: number): AuthoringTurn => ({ seq, role: "person", state: "answered", text: "x", base_revision: 0, at: AT });
const agent = (seq: number): AuthoringTurn => ({ seq, role: "assistant", state: "answered", text: "", base_revision: 0, at: AT });

beforeEach(reset);

describe("a card", () => {
  it("has a titled header, a body, and its actions on the right", () => {
    render(<Card icon="question" title="Question for you" actions={<button type="button">Answer</button>}>
      <p>Paired?</p>
    </Card>);
    const card = screen.getByRole("group", { name: "Question for you" });
    expect(within(card).getByText("Paired?")).toBeVisible();
    expect(within(card).getByTestId("card-actions")).toContainElement(screen.getByRole("button", { name: "Answer" }));
  });
});

describe("the action area", () => {
  const question = () => card(2, "question", { kind: "asked", id: "q1", question: "Paired?", shape: "yes_no",
    options: [], unit: "", type_id: null });

  it("holds the agent's question while it is the last word, and answers it", () => {
    const events = [said(1, "x"), call(2, "ask", "a"), result(2, "ask", "a"), question(), ended(2, "asked")];
    const waiting = waitingQuestion([person(1), agent(2)], events, false);
    expect(waiting?.id).toBe("q1");
    const onAnswer = vi.fn();
    render(<MemoryRouter><ActionArea question={waiting} onAnswer={onAnswer} /></MemoryRouter>);
    fireEvent.click(screen.getByRole("button", { name: "Yes" }));
    expect(onAnswer).toHaveBeenCalledWith("q1", true);
  });

  it("holds nothing once the person has said more, or while the agent works", () => {
    const events = [said(1, "x"), question(), ended(2, "asked"), said(3, "never mind")];
    expect(waitingQuestion([person(1), agent(2), person(3)], events, false)).toBeNull();
    expect(waitingQuestion([person(1), agent(2)], [said(1, "x"), question()], true)).toBeNull();
  });
});

describe("a turn waiting for permission", () => {
  const held = () => card(2, "permission", { calls: [
    { call_id: "c", name: "choose_tool", arguments: {}, label: "Chose HISAT2 for alignment.bam", because: "little memory" },
  ] });
  const waitingTurn = (): AuthoringTurn => ({ seq: 2, role: "assistant", state: "waiting", text: "", base_revision: 0, at: AT });

  it("is pinned with each change and its reason, and Allow or Deny answers it", () => {
    const events = [said(1, "x"), call(2, "choose_tool", "c"), held(), ended(2, "answered")];
    const waiting = waitingPermission([person(1), waitingTurn()], events);
    expect(waiting?.seq).toBe(2);
    const onPermit = vi.fn();
    render(<MemoryRouter><ActionArea question={null} permission={waiting} onAnswer={vi.fn()} onPermit={onPermit} /></MemoryRouter>);
    const pinned = screen.getByRole("group", { name: "Ask first: change the pipeline?" });
    expect(pinned).toHaveTextContent("Chose HISAT2 for alignment.bam");
    expect(pinned).toHaveTextContent("little memory");
    fireEvent.click(within(pinned).getByRole("button", { name: "Allow" }));
    expect(onPermit).toHaveBeenCalledWith(2, true);
    fireEvent.click(within(pinned).getByRole("button", { name: "Deny" }));
    expect(onPermit).toHaveBeenCalledWith(2, false);
  });

  it("is nothing once the turn is no longer waiting", () => {
    expect(waitingPermission([person(1), agent(2)], [said(1, "x"), held()])).toBeNull();
  });
});
