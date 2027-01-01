import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

/** **The forge switch has one reader**, `forge/useForgeOn.ts`: every forge door renders inside
 *  `ForgeOnly`, so a door added elsewhere cannot forget the switch (usability part 1). */
const SRC = join(import.meta.dirname, "..");
const SKIP = [/^api\//, /^wiener\/api\//, /\.test\.tsx?$/, /node_modules/];

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    if (name === "node_modules") return [];
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : /\.tsx?$/.test(name) ? [path] : [];
  });
}

describe("one reader of the forge switch", () => {
  it("only useForgeOn.ts asks /health/forge", () => {
    const sources = files(SRC).map((p) => relative(SRC, p)).filter((p) => !SKIP.some((s) => s.test(p)));
    expect(sources.length).toBeGreaterThan(50);
    const readers = sources.filter((p) => readFileSync(join(SRC, p), "utf8").includes("/health/forge"));
    expect(readers).toEqual(["forge/useForgeOn.ts"]);
  });
});
