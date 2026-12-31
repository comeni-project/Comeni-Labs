import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";

it("the setting row knows no particular setting: no key and no switch on a kind (issue 695)", () => {
  const row = readFileSync(join(import.meta.dirname, "SettingRow.tsx"), "utf8");
  expect(row.length).toBeGreaterThan(500);
  expect(row).not.toMatch(/switch\s*\(\s*setting\.kind/);
  expect(row).not.toMatch(/"(running|models|registry|retention|system|building|appearance)\.[a-z_]+"/);
});

it("names a model one way: modelName in providers.ts, nowhere else (issue 698)", () => {
  const dir = import.meta.dirname;
  const files = readdirSync(dir).filter((f) => f.endsWith(".tsx") && !f.includes(".test."));
  expect(files.length).toBeGreaterThan(5);
  const copies = files.filter((f) => /\.slice\([^)]*indexOf\("\/"\)/.test(readFileSync(join(dir, f), "utf8")));
  expect(copies).toEqual([]);
});

it("the page asks the registry about a control and never names one (issue 700)", () => {
  const page = readFileSync(join(import.meta.dirname, "SettingsPage.tsx"), "utf8");
  expect(page.length).toBeGreaterThan(500);
  expect(page).not.toMatch(/control\s*===\s*"/);
});
