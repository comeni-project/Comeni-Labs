import { describe, expect, it } from "vitest";

import { lineDiff, runsOf } from "./diff";

describe("a line diff", () => {
  it("keeps unchanged lines and marks what was removed and added, in order", () => {
    const rows = lineDiff("a\nb\nc\nd", "a\nB\nc\nd\ne");
    expect(rows.map((r) => [r.kind, r.text])).toEqual([
      ["same", "a"], ["removed", "b"], ["added", "B"], ["same", "c"], ["same", "d"], ["added", "e"],
    ]);
  });

  it("is everything added when there was nothing before", () => {
    expect(lineDiff("", "x\ny").map((r) => r.kind)).toEqual(["added", "added"]);
  });

  it("groups neighbouring changed lines into one change to step through", () => {
    const rows = lineDiff("a\nb\nc\nd\ne", "a\nB\nC\nd\nE");
    // rows: a, -b, -c, +B, +C, d, -e, +E
    expect(runsOf(rows)).toEqual([1, 6]);
  });
});
