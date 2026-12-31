import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";

it("the setting row knows no particular setting: no key and no switch on a kind (issue 695)", () => {
  const row = readFileSync(join(import.meta.dirname, "SettingRow.tsx"), "utf8");
  expect(row.length).toBeGreaterThan(500);
  expect(row).not.toMatch(/switch\s*\(\s*setting\.kind/);
  expect(row).not.toMatch(/"(running|models|registry|retention|system|building|appearance)\.[a-z_]+"/);
});
