import { expect, it } from "vitest";

import { kept } from "./useMachine";

it("keeps ten minutes of samples and drops the older ones", () => {
  const now = 1_000_000;
  const old = { at_ms: now - 11 * 60_000, cpu: 1, memory: 1 };
  const recent = { at_ms: now - 60_000, cpu: 2, memory: 2 };
  expect(kept([old, recent], { at_ms: now, cpu: 3, memory: 3 })).toEqual([recent, { at_ms: now, cpu: 3, memory: 3 }]);
});
