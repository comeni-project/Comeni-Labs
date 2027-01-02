import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { STEPS } from "../onboarding/steps";
import { GUIDES } from "./guides";
import { TOURS } from "./tours";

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

  it("every tour stop's target exists", () => {
    const targets = Object.values(TOURS).flatMap((t) => t.stops.flatMap((s) => [s.target, ...(s.act ? [s.act.target] : [])]));
    expect(targets.length).toBeGreaterThan(7);
    // A target built from a template (`build.step.star_align`) passes when a component renders
    // that template (`data-guide={\`build.step.${`).
    const template = (t: string) => rendered.includes(`data-guide={\`${t.slice(0, t.lastIndexOf(".") + 1)}\${`);
    // Passed to a component that renders it (`<Panel guide="…">`, a line's `guide: "…"`).
    const passed = (t: string) => rendered.includes(`guide="${t}"`) || rendered.includes(`guide: "${t}"`);
    expect(targets.filter((t) => !rendered.includes(`data-guide="${t}"`) && !template(t) && !passed(t))).toEqual([]);
  });

  it("every card line names a fact the server answers", () => {
    const facts = SCHEMA.match(/FactKey: ([^;]+);/)?.[1] ?? "";
    expect(facts).not.toBe("");
    expect(STEPS.filter((s) => !facts.includes(`"${s.fact}"`)).map((s) => s.id)).toEqual([]);
  });
});
