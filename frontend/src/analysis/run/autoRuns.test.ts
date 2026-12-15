import { expect, it } from "vitest";

import type { CardEvent } from "../../chat/events";
import { autoRuns } from "./ConsolePage";

const command = (seq: number, read_only: boolean): CardEvent => ({
  seq, at: null, kind: "card", turn: 3, card: "command",
  body: { kind: "command", command: `cat ${seq}`, read_only, because: "to see" },
});

it("runs read-only suggestions only in a reply to the person, at most three (Checkpoint D)", () => {
  const cards = [command(1, true), command(2, false), command(3, true), command(4, true), command(5, true)];
  expect(autoRuns(cards, new Set(), true).map((c) => c.command)).toEqual(["cat 1", "cat 3", "cat 4"]);
  expect(autoRuns(cards, new Set(["card-1"]), true).map((c) => c.id)).toEqual(["card-3", "card-4", "card-5"]);
  // A reply to the output the page sent back itself runs nothing: no chain of model calls.
  expect(autoRuns(cards, new Set(), false)).toEqual([]);
});

it("runs only command cards", () => {
  const question: CardEvent = { seq: 9, at: null, kind: "card", turn: 3, card: "question", body: { kind: "asked" } };
  expect(autoRuns([question, command(1, true)], new Set(), true).map((c) => c.id)).toEqual(["card-1"]);
});
