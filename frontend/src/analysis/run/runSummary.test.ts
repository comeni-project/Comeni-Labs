import { expect, it } from "vitest";

import { runSummary, type RunNode } from "./model";

const node = (id: string, done: number, total: number, failed = 0, running = 0): RunNode =>
  ({ id, process: id.toUpperCase(), done, failed, running, total, attempts: done + failed });
const seven = (done: number) => Array.from({ length: 7 }, (_, i) => node(`s${i}`, i < done ? 1 : 0, i < done ? 1 : 0));

it("a finished run says every step and where it ran", () => {
  expect(runSummary({ nodes: seven(7), ended: true, elapsed: "24 min 27 s", where: "this computer" }))
    .toBe("7 of 7 steps · no failures · 24 min 27 s on this computer");
});

it("a running run counts the steps finished so far", () => {
  const nodes = [...seven(5).slice(0, 5), node("s5", 0, 2, 0, 1), node("s6", 0, 0)];
  expect(runSummary({ nodes, ended: false, elapsed: "8 min 02 s", where: "this computer" }))
    .toBe("5 of 7 steps · no failures · 8 min 02 s on this computer");
});

it("a failed run says how many failed", () => {
  const nodes = [...seven(5).slice(0, 5), node("s5", 0, 1, 1), node("s6", 0, 0)];
  expect(runSummary({ nodes, ended: true, elapsed: "12 min", where: "this computer" }))
    .toContain("1 failed");
});

it("a finished run whose record lacks steps says they did not run", () => {
  expect(runSummary({ nodes: seven(2), ended: true, elapsed: "7 min 55 s", where: "this computer" }))
    .toBe("2 of 7 steps ran · 5 did not run · no failures · 7 min 55 s on this computer");
});

it("a run elsewhere names no computer", () => {
  expect(runSummary({ nodes: seven(7), ended: true, elapsed: "3 min", where: null }))
    .toBe("7 of 7 steps · no failures · 3 min");
});
