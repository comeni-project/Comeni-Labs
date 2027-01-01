import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

/** **A door to setting up a model opens the guide** (usability part 5): `guideAddress`, never a
 *  bare `/settings#models`, so every door lands on the same highlighted place. */
const SRC = join(import.meta.dirname, "..");
const SKIP = [/^api\//, /^wiener\/api\//, /\.test\.tsx?$/];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    if (name === "node_modules") return [];
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : /\.tsx?$/.test(name) ? [path] : [];
  });
}

describe("set-up-a-model doors", () => {
  it("none links to Settings' model section but through the guide", () => {
    const sources = files(SRC).map((p) => relative(SRC, p)).filter((p) => !SKIP.some((s) => s.test(p)));
    expect(sources.length).toBeGreaterThan(50);
    expect(sources.filter((p) => readFileSync(join(SRC, p), "utf8").includes("/settings#models"))).toEqual([]);
  });
});
