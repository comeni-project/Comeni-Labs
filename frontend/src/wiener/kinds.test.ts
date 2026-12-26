/** Wiener's phases are read from what it serves (audit 4, X7). */
import { describe, expect, it, vi } from "vitest";

import recorded from "../testing/wiener-kinds.json";
import { TONES, UNKNOWN, lookOf } from "../ui/tones";

vi.unmock("./kinds");
const { phaseOf, wordsOf, hasEnded } = await import("./kinds");
const kinds = recorded as import("./kinds").WienerKinds;

describe("served phases", () => {
  it("names a starting run as Starting", () => {
    expect(phaseOf(kinds, "launching")?.words).toBe("Starting");
  });

  it("has a colour for every tone it serves", () => {
    expect(kinds.phases.length).toBeGreaterThan(0);
    for (const p of kinds.phases) expect(TONES[p.tone]).toBeDefined();
  });

  it("gives one phase one look wherever it is drawn", () => {
    expect(lookOf(phaseOf(kinds, "queued"))).toBe(TONES.waiting);
    expect(lookOf(phaseOf(kinds, "failed"))).toBe(lookOf(phaseOf(kinds, "lost")));
  });

  it("shows no raw id before the kinds load", () => {
    expect(wordsOf(undefined, "launching")).toBe("");
    expect(lookOf(phaseOf(undefined, "launching"))).toBe(UNKNOWN);
    expect(hasEnded(undefined, "succeeded")).toBe(false);
  });
});
