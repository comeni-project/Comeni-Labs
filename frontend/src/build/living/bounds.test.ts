import { expect, it } from "vitest";
import { boundsOf } from "./bounds";

it("bounds only the steps asked for, so a lit path can be fitted without the rest", () => {
  const at = { trim: { x: 0, y: 0 }, align: { x: 300, y: 100 }, count: { x: 600, y: 40 }, far: { x: 2000, y: 900 } };
  expect(boundsOf(["align", "count"], at, () => 200, () => 120)).toEqual({ x: 300, y: 40, w: 500, h: 180 });
});

it("skips a step with no place yet, and has no bounds for none", () => {
  expect(boundsOf(["gone"], {}, () => 200, () => 120)).toBeNull();
  expect(boundsOf([], { a: { x: 0, y: 0 } }, () => 200, () => 120)).toBeNull();
});
