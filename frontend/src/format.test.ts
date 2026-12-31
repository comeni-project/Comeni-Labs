import { describe, expect, it } from "vitest";

import { ABSENT, ago, bytes, sizeParts, usedOf } from "./format";

describe("bytes", () => {
  it("says a size one way everywhere", () => {
    expect(bytes(0)).toBe("0 B");
    expect(bytes(1023)).toBe("1023 B");
    expect(bytes(1536)).toBe("1.5 KB");
    expect(bytes(52428800)).toBe("50 MB");
    expect(bytes(3.2 * 2 ** 30)).toBe("3.2 GB");
  });

  it("says nothing is known when there is no size", () => {
    expect(bytes(null)).toBe(ABSENT);
    expect(bytes(undefined)).toBe(ABSENT);
  });
});

describe("ago", () => {
  const now = Date.parse("2026-12-22T12:00:00Z");
  const before = (ms: number) => new Date(now - ms).toISOString();

  it("says how long ago in plain words", () => {
    expect(ago(before(30_000), now)).toBe("just now");
    expect(ago(before(60_000), now)).toBe("1 minute ago");
    expect(ago(before(3 * 3_600_000), now)).toBe("3 hours ago");
    expect(ago(before(2 * 86_400_000), now)).toBe("2 days ago");
  });
});

describe("a size in parts, and one size of another", () => {
  it("splits a size into its number and unit, as bytes says it", () => {
    expect(sizeParts(180 * 2 ** 30)).toEqual(["180", "GB"]);
    expect(sizeParts(1.5 * 1024)).toEqual(["1.5", "KB"]);
  });

  it("says how much of a total is used, in the total's unit and whole numbers", () => {
    expect(usedOf(13.4 * 2 ** 30, 31.75 * 2 ** 30)).toBe("13 of 32 GB");
    expect(usedOf(600 * 2 ** 20, 2 * 2 ** 30)).toBe("1 of 2 GB");
  });
});
