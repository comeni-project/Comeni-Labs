import { beforeEach, describe, expect, it } from "vitest";

import { call, card, ended, reset, result, text } from "./testEvents";
import { turnNodes } from "./trail";

beforeEach(reset);

describe("a turn's trail", () => {
  it("folds each run of steps between pieces of text into one activity", () => {
    const nodes = turnNodes([
      text(2, "Let me look."), call(2, "read_goal", "a"), result(2, "read_goal", "a"),
      call(2, "read_step", "b"), result(2, "read_step", "b"),
      text(2, "Now I change it."), call(2, "set_value", "c"), result(2, "set_value", "c"),
      text(2, "Done."), ended(2, "answered"),
    ]);
    expect(nodes.map((n) => n.type)).toEqual(["text", "activity", "text", "activity", "text", "end"]);
    const first = nodes[1];
    expect(first.type === "activity" && first.steps.map((s) => s.call.name)).toEqual(["read_goal", "read_step"]);
  });

  it("keeps a step without its result as the one running", () => {
    const nodes = turnNodes([call(2, "resolve", "a")]);
    expect(nodes).toHaveLength(1);
    expect(nodes[0].type === "activity" && nodes[0].steps[0].result).toBeUndefined();
  });

  it("draws a tool that puts a card as its card, not as a step", () => {
    const nodes = turnNodes([
      call(2, "read_goal", "a"), result(2, "read_goal", "a"),
      call(2, "ask", "q"), result(2, "ask", "q"),
      card(2, "question", { kind: "asked", id: "q1", question: "Paired?", shape: "yes_no", options: [] }),
      ended(2, "asked"),
    ]);
    expect(nodes.map((n) => n.type)).toEqual(["activity", "card", "end"]);
    expect(nodes[0].type === "activity" && nodes[0].steps.map((s) => s.call.name)).toEqual(["read_goal"]);
  });
});
