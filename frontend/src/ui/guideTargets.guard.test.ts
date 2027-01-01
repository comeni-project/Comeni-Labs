import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { STEPS } from "../onboarding/steps";
import { GUIDES } from "./guides";

/** **Every guide rings something real** (onboarding part 1): a guide's target is rendered by a
 *  component as `data-guide="<target>"`, or it is a settings key (every settings row renders
 *  `data-guide={setting.key}`). A target nothing renders would ship a ring around nothing. Every
 *  card line names a fact the server answers. */
const SRC = join(import.meta.dirname, "..");
const ROOT = join(SRC, "..", "..");
const CATALOGUE = readFileSync(join(ROOT, "packages/comeni-core/src/comeni_core/settings/catalogue.py"), "utf8");
const SCHEMA = readFileSync(join(SRC, "api/schema.d.ts"), "utf8");

function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? files(path) : /\.tsx$/.test(name) && !/\.test\.tsx$/.test(name) ? [path] : [];
  });
}

const rendered = files(SRC).map((p) => readFileSync(p, "utf8")).join("\n");

describe("guide targets", () => {
  it("every guide's target exists", () => {
    const targets = Object.entries(GUIDES).map(([id, g]) => [id, g.target] as const);
    expect(targets.length).toBeGreaterThan(3);
    const missing = targets.filter(([, t]) =>
      !rendered.includes(`data-guide="${t}"`) && !CATALOGUE.includes(`key="${t}"`) && !CATALOGUE.includes(`"${t}",`));
    expect(missing).toEqual([]);
  });

  it("every card line names a fact the server answers", () => {
    const facts = SCHEMA.match(/FactKey: ([^;]+);/)?.[1] ?? "";
    expect(facts).not.toBe("");
    expect(STEPS.filter((s) => !facts.includes(`"${s.fact}"`)).map((s) => s.id)).toEqual([]);
  });
});
