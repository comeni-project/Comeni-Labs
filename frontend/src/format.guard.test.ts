import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "vitest";

/** Sizes and times are said one way: `format.ts`. A second formatter, or a unit spelled out
 *  beside a division, says the same size differently on another screen (audit 4, X13). */
const SRC = join(import.meta.dirname, ".");
const SKIP = [/^api\//, /^wiener\/api\//, /\.test\.tsx?$/, /^format\.ts$/];
const FORMATTER = /function (bytes|size|ago)\b|const (bytes|size|ago|gb) = \(/;
/** A unit written after a computed number: `${n / 1024} KB`. Literal sizes in sample data are
 *  not formatting and are not matched. */
const UNIT = /\$\{[^}]*\}\s?(B|KB|MB|GB|TB)\b/;

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : /\.tsx?$/.test(name) ? [path] : [];
  });
}

describe("one formatter for sizes and times", () => {
  it("has no other formatter and no hand-written unit", () => {
    const sources = files(SRC).map((p) => relative(SRC, p)).filter((p) => !SKIP.some((s) => s.test(p)));
    expect(sources.length).toBeGreaterThan(50);
    const found = sources.filter((p) => {
      const text = readFileSync(join(SRC, p), "utf8");
      return FORMATTER.test(text) || UNIT.test(text);
    });
    expect(found).toEqual([]);
  });
});
