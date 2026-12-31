import { expect, it } from "vitest";

import { numbered, ownerOf, type RunRow } from "./model";

const run = (id: string, at: string, analysis: string | null) =>
  ({ id, submitted_at: at, analysis, phase: "succeeded" }) as unknown as RunRow;

it("numbers an analysis's runs in the order they were sent, newest first", () => {
  const runs = [run("r2", "2026-11-17T11:00", "d1"), run("r1", "2026-11-17T10:00", "d1")];
  expect(numbered(runs).map(({ run: r, n }) => [r.id, n])).toEqual([["r2", 2], ["r1", 1]]);
});

it("finds a run's analysis by the one key, and none for a run no analysis sent", () => {
  const drafts = [{ id: "d1", run_identity: "same" }, { id: "d2", run_identity: "same" }];
  expect(ownerOf(run("r", "2026-11-17T10:00", "d2"), drafts)?.id).toBe("d2");
  // Same pipeline, no analysis named: never guessed from the digest (keys and one source).
  expect(ownerOf(run("r", "2026-11-17T10:00", null), drafts)).toBeUndefined();
});
