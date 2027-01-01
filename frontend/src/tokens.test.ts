import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";

const SRC = join(import.meta.dirname, ".");

/** Every source file the app ships, as `[path, text]`. */
function sources(): [string, string][] {
  const out: [string, string][] = [];
  const walk = (dir: string) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name);
      if (entry.isDirectory()) {
        // `api/` is generated and `wiener/api/` with it — neither carries CSS.
        if (entry.name !== "api" && entry.name !== "node_modules") walk(path);
      } else if (/\.(tsx|ts|css)$/.test(entry.name) && !entry.name.endsWith(".test.ts")) {
        out.push([path, readFileSync(path, "utf8")]);
      }
    }
  };
  walk(SRC);
  return out;
}

/** Every `var(--name)` the app references, fallback chains included. */
function referenced(): Map<string, string[]> {
  const found = new Map<string, string[]>();
  for (const [path, text] of sources()) {
    // `var(--x)` and `var(--x, fallback)` both — the comma form is how `--advisory`
    // hid: a fallback chain where BOTH names were undefined renders as inherited.
    for (const match of text.matchAll(/var\(\s*--([a-z0-9-]+)/g)) {
      const name = match[1];
      found.set(name, [...(found.get(name) ?? []), path]);
    }
  }
  return found;
}

/** The seven movements, plus the two utilities that travel with them.
 *
 *  Listed rather than discovered, because the point of the list is that adding a sixth is a
 *  design decision — `docs/explanation/visual-identity.md`, Motion (the sixth, `travel`, was one: #702; the seventh, `drop-ants` and `drop-nod`, another, 2027-01-01). A name that is not here cannot be caught by this guard,
 *  which is the trade: a closed list catches a deleted rule and misses an invented class, and
 *  the invented one is what code review is for.
 */
const MOVEMENTS = ["settle", "stagger", "grow-x", "flow", "live", "blink", "lift", "travel", "drop-ants", "drop-nod", "tnum"];

/** The layout utilities, which fail the same silent way: `className="band"` with no rule is a
 *  one-column grid that looks like a deliberate one-column grid. */
const LAYOUT = ["band", "tbl", "withRail"];

const SYSTEM = [...MOVEMENTS, ...LAYOUT];

/** Where each design-system class is worn, by file. */
function wearing(): Map<string, string[]> {
  const found = new Map<string, string[]>();
  for (const [path, text] of sources()) {
    if (path.endsWith("main.css")) continue; // where they are DEFINED, not worn
    for (const name of SYSTEM) {
      // In a `className` string a class is bounded by whitespace or the quote; the escape is
      // because `grow-x` carries a `-`, which is not a regex metacharacter but reads as one.
      const worn = new RegExp(`(^|[\\s"'\`])${name.replace("-", "\\-")}([\\s"'\`]|$)`, "m");
      if (worn.test(text)) found.set(name, [...(found.get(name) ?? []), path]);
    }
  }
  return found;
}

it("defines every custom property the app references", () => {
  // Five hover states in the builder were dead CSS from Plan 3C until 2026-08-24, because
  // `hover:bg-[var(--hover)]` referenced a property nobody had defined — and two more,
  // `--profiled` and `--settled`, were names for tiers that never existed in the palette.
  // A grep is the only thing that can catch this: an undefined var() is not an error, it is
  // silence. It renders as inherited and looks deliberate.
  const defined = readFileSync(join(SRC, "tokens.css"), "utf8")
    + readFileSync(join(SRC, "main.css"), "utf8");

  const missing = [...referenced()]
    .filter(([name]) => !defined.includes(`--${name}:`))
    .map(([name, where]) => `--${name} (${[...new Set(where)].join(", ")})`);

  expect(missing).toEqual([]);
});

it("finds something, so it cannot pass by reaching nothing", () => {
  // A67's lesson: a scan that reaches nothing reports nothing. If the walk breaks, the test
  // above goes vacuously green rather than red.
  expect(referenced().size).toBeGreaterThan(15);
  expect(referenced().has("hover")).toBe(true);
});

/** Every palette token worn as a Tailwind colour utility — `text-ink-4`, `bg-paper-2` — by file.
 *
 *  **Only names that are tokens.** `text-center`, `bg-transparent` and `text-label` are Tailwind's
 *  or the theme's own, and are not this guard's business; a name defined as `--<name>:` in
 *  `tokens.css` and worn as `text-<name>` is exactly the shape that went dark.
 */
function tokenUtilities(): Map<string, string[]> {
  const tokens = new Set(
    [...readFileSync(join(SRC, "tokens.css"), "utf8").matchAll(/--([a-z0-9-]+)\s*:/g)].map((m) => m[1]),
  );
  const found = new Map<string, string[]>();
  for (const [path, text] of sources()) {
    if (path.endsWith(".css")) continue;
    for (const match of text.matchAll(/(?:^|[\s"'`:])(text|bg|border)-([a-z][a-z0-9-]*[a-z0-9])(?=[\s"'`]|$)/gm)) {
      const [, prefix, name] = match;
      if (!tokens.has(name)) continue;
      const key = `${prefix}-${name}`;
      found.set(key, [...(found.get(key) ?? []), path]);
    }
  }
  return found;
}

it("maps every palette token worn as a colour utility into the theme", () => {
  // `text-ink-4` was worn in five files — the Sends row, a setting's `via`, the run sheet's
  // process names — and rendered at full ink in every one, because `@theme` mapped `ink`,
  // `ink-2` and `ink-3` and stopped. **An unmapped utility generates no CSS**, so it inherits,
  // and inheriting the brightest ink reads as a deliberate choice. The custom-property guard
  // above cannot see it: nothing references `var(--color-ink-4)`, nothing is undefined, the
  // class simply means nothing. Found by putting the first-run screen beside `LivingOpen`.
  const theme = readFileSync(join(SRC, "main.css"), "utf8");
  const unmapped = [...tokenUtilities()]
    .filter(([key]) => {
      const name = key.slice(key.indexOf("-") + 1);
      return !theme.includes(`--color-${name}:`) && !(key.startsWith("text-") && theme.includes(`--text-${name}:`));
    })
    .map(([key, where]) => `${key} (${[...new Set(where)].map((p) => p.slice(SRC.length + 1)).join(", ")})`);
  expect(unmapped).toEqual([]);
});

it("reaches the utilities it checks, so it cannot pass by finding none", () => {
  expect(tokenUtilities().has("text-now-ink")).toBe(true);
  expect(tokenUtilities().has("text-ink-3")).toBe(true);
  expect(tokenUtilities().size).toBeGreaterThan(5);
});

it("names no colour outside the token file", () => {
  // **This is what made swapping the whole palette cheap**, and until 2026-08-30 it held by
  // convention alone. Migrating the product to Observatory touched `tokens.css` and one
  // `@theme` mirror and nothing else, because not one component names a colour: no hex, no
  // `rgba(`, no `bg-slate-700`. A single `#fff` would have been invisible on a light ground
  // and a hole in a dark one.
  //
  // Three spellings, because a palette leaks in three ways and blocking two of them just moves
  // the leak. `test_egress.py` learned the same thing — the rule became an allowlist because a
  // blocklist can only forbid what somebody already thought of.
  const TAILWIND_HUES =
    "white|black|slate|gray|grey|zinc|neutral|stone|red|orange|amber|yellow|lime|green|" +
    "emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
  const leaks = sources()
    .filter(([path]) => !path.endsWith("tokens.css"))
    .flatMap(([path, text]) => {
      const code = text
        .replace(/\/\*[\s\S]*?\*\//g, "")
        .replace(/(^|[^:])\/\/.*$/gm, "$1");
      return [
        ...[...code.matchAll(/#[0-9A-Fa-f]{3,8}\b/g)].map((m) => `${m[0]} in ${path}`),
        ...[...code.matchAll(/\b(?:rgba?|hsla?)\(/g)].map((m) => `${m[0]} in ${path}`),
        ...[...code.matchAll(
          new RegExp(`\\b(?:bg|text|border|fill|stroke)-(?:${TAILWIND_HUES})\\b`, "g"),
        )].map((m) => `${m[0]} in ${path}`),
      ];
    });

  expect(leaks).toEqual([]);
});

it("declares one easing curve, in the source", () => {
  // **This is the half a source scan can prove, and it is not the whole claim.** The shipped
  // stylesheet is where "one curve" is true or false, and it was FALSE the first time it was
  // checked: `transition-colors` (eleven callers) and `animate-pulse` (one) each emitted
  // Tailwind's own easing, so `dist/` carried three curves while `tokens.css` claimed one.
  // Fixed by overriding `--default-transition-timing-function` and `--animate-pulse` in
  // `@theme` rather than by rewriting twelve call sites.
  //
  // The compiled check is `grep -o 'cubic-bezier([^)]*)' dist/assets/*.css | sort -u`, which
  // needs a production build and so does not belong in the unit suite. It is written down in
  // the visual identity page so the next person can run it, and this guard holds the source half.
  // **Comments are stripped first, and the guard needed it immediately.** Both of this file's
  // sibling comments quote the curves they replaced — a value named in prose is documentation,
  // not a declaration, and a scan that cannot tell them apart makes the honest habit of writing
  // down what you changed into a test failure.
  const code = (text: string) =>
    text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");

  const curves = sources()
    .filter(([path]) => path.endsWith(".css") || path.endsWith(".tsx"))
    .flatMap(([path, text]) =>
      [...code(text).matchAll(/cubic-bezier\([^)]*\)/g)].map((m) => `${m[0]} (${path})`),
    )
    // The one occurrence allowed to name a curve is `--ease`, the token that defines it.
    .filter((found) => !found.startsWith("cubic-bezier(.32, .72, 0, 1)"));

  expect(curves).toEqual([]);
});

it("keeps sideways scrolling inside the one container allowed to have it", () => {
  // **`.tbl` is the only horizontal scrolling the design system declares.** The page body never
  // scrolls sideways — `docs/explanation/visual-identity.md`, Motion — and the way that guarantee is lost is a
  // well-meant `overflow-x` on a page shell, added to stop one wide table from clipping.
  //
  // **What this does NOT police, deliberately:** a component putting `overflow-x-auto` on its
  // own `<pre>`. Three do — a drift excerpt, gate output, an artifact excerpt — and that is the
  // same rule working, not a breach of it: wide content scrolls in its own container.
  //
  // **And what it CANNOT check**, stated rather than implied: whether the rendered page actually
  // overflows. happy-dom has no layout engine, so there is no honest assertion about real
  // widths here, and a test that pretended otherwise would be the green tick over an open hole
  // this file's other guard exists to warn about. This checks the declarations it can see.
  const css = readFileSync(join(SRC, "main.css"), "utf8");
  const rules = [...css.matchAll(/([^{}]+)\{([^}]*overflow-x[^}]*)\}/g)]
    .map(([, selector]) => selector.trim().split("\n").pop()!.trim());
  expect(rules).toEqual([".tbl"]);

  // The Shell is the frame every route renders inside; an `overflow-x` here is a page-level one.
  const shell = readFileSync(join(SRC, "app", "Shell.tsx"), "utf8");
  expect(shell).not.toMatch(/overflow-x/);
});

it("defines every motion class the app wears", () => {
  // **The same silence, one layer up.** An undefined `var()` renders as inherited and looks
  // deliberate; a `className="settle"` whose rule nobody wrote renders as *nothing moves*,
  // which looks exactly like the reduced-motion path working correctly. Neither is an error.
  //
  // This was the actual gap on 2026-08-30. The token guard above was already general — it
  // walks every file and every `var()` — so what was missing was never a broader version of
  // it, it was this.
  const defined = readFileSync(join(SRC, "main.css"), "utf8");

  const missing = [...wearing()]
    .filter(([name]) => !new RegExp(`^\\.${name.replace("-", "\\-")}[\\s,{:]`, "m").test(defined))
    .map(([name, where]) => `.${name} (${[...new Set(where)].join(", ")})`);

  expect(missing).toEqual([]);
});

it("sets every face in the family the artboards use, and bundles it", () => {
  // **The defect this exists for.** The app declared `--font-display: Georgia, … serif` and
  // loaded no webfont at all, so the front door's headline — the first thing anybody sees —
  // rendered in a serif that appears nowhere in the design, and every other screen fell back to
  // the system sans. **314 tests passed throughout**: a typeface is invisible to a suite that
  // only ever reads text content, which is why this reads the stylesheet instead.
  const tokens = readFileSync(join(SRC, "tokens.css"), "utf8");
  const main = readFileSync(join(SRC, "main.css"), "utf8");

  // The redesign board (#511) sets Inter for the interface and JetBrains Mono for data.
  for (const [role, face] of [["--font-ui", /Inter/], ["--font-display", /Inter/],
    ["--font-data", /JetBrains Mono/]] as const) {
    const line = tokens.split("\n").find((l) => l.trimStart().startsWith(`${role}:`));
    expect(line, `${role} is not declared`).toBeTruthy();
    expect(line, `${role} names a face the boards do not use`).toMatch(face);
  }

  // No serif anywhere: the artboards are one family in two cuts. **`sans-serif` is not a
  // serif**, and the first version of this line matched it — a scan whose own trailing fallback
  // trips it is a scan that gets deleted rather than obeyed, which is the third time that shape
  // has turned up in two days. Named families and a `serif` that stands on its own.
  expect(tokens).not.toMatch(/--font-[a-z-]+:[^;]*(?:Georgia|Times|Iowan|ui-serif|[ ,]serif)/);

  // **Bundled, not fetched** — invariant 13. A Google Fonts `<link>` would render the design on
  // the hosted instance and the fallback stack in an air-gapped laboratory, which is
  // "self-hosted is a degraded tier" arriving as a stylesheet.
  expect(main).toMatch(/@import "@fontsource-variable\/inter"/);
  expect(main).toMatch(/@import "@fontsource-variable\/jetbrains-mono"/);
  expect(main).not.toMatch(/@import "@fontsource-variable\/(lexend|geist)/);
  expect(main).not.toMatch(/fonts\.googleapis\.com/);
});

it("paints a plain ground: no field, no translucent panels", () => {
  const shell = readFileSync(join(SRC, "app/Shell.tsx"), "utf8");
  expect(shell).not.toMatch(/<Field\b/);
  const left = sources().filter(([, text]) =>
    /\bfield-(?:breathe|spin|scan|rule|vignette)\b|--(?:panel|scan-line|rule-line)\b|\bbg-panel\b/.test(text))
    .map(([p]) => p.slice(SRC.length + 1));
  expect(left).toEqual([]);
});

it("watches classes that are actually worn, so it cannot pass by finding none", () => {
  // A67 again, and it matters more here than above: `wearing()` returns only the classes it
  // FOUND, so a broken walk yields an empty map and the test above passes with nothing checked.
  const worn = wearing();
  expect(worn.size).toBeGreaterThan(0);
  // `live` and `breathe` predate the system and have known callers — `runs/Graph.tsx` and
  // `runs/Console.tsx`. If `live` stops being found, the walk broke rather than the code.
  expect(worn.has("live")).toBe(true);
});

/** The custom properties one theme sets: the light `:root`, the explicit dark choice, or the
 *  dark block a dark system turns on. Read from `tokens.css` as text, comments removed. */
function palette(theme: "light" | "dark" | "media"): Map<string, string> {
  const css = readFileSync(join(SRC, "tokens.css"), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const opener = {
    light: /(?:^|\n):root\s*{/,
    dark: /:root\[data-theme="dark"\]\s*{/,
    media: /@media \(prefers-color-scheme: dark\)\s*{\s*:root:not\(\[data-theme="light"\]\)\s*{/,
  }[theme];
  const start = css.search(opener);
  if (start < 0) return new Map();
  const open = css.indexOf("{", css.indexOf(":root", start) + 1);
  const body = css.slice(open + 1, css.indexOf("}", open));
  return new Map([...body.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]));
}

/** The WCAG 2 contrast ratio of two `#RRGGBB` colours. */
function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, bl] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

it("sets the same tokens in every theme", () => {
  const light = [...palette("light").keys()].sort();
  expect(light.length).toBeGreaterThan(30);
  expect([...palette("dark").keys()].sort()).toEqual(light);
  expect([...palette("media").keys()].sort()).toEqual(light);
  expect(palette("media")).toEqual(palette("dark"));
});

it("wears the brand: Paper in light, Graphite in dark, the accent on the main action (#704)", () => {
  const light = palette("light");
  const dark = palette("dark");
  expect([light.get("--paper"), light.get("--surface"), light.get("--ink"), light.get("--line")])
    .toEqual(["#F5F2EA", "#FFFFFF", "#16181D", "#E3DED1"]);
  expect([light.get("--action"), light.get("--on-action")]).toEqual(["#0B7F86", "#FFFFFF"]);
  expect([dark.get("--paper"), dark.get("--surface"), dark.get("--ink"), dark.get("--line")])
    .toEqual(["#111111", "#1A1A1A", "#EDEDED", "#2B2B2B"]);
  expect([dark.get("--action"), dark.get("--on-action")]).toEqual(["#5FD9D9", "#111111"]);
  // The files' colour must not read as the action: it left cyan when the accent took it.
  expect(dark.get("--regions")).not.toEqual(dark.get("--action"));
  expect(light.get("--regions")).not.toEqual(light.get("--action"));
});

it("lets an explicit light choice beat a dark system", () => {
  const css = readFileSync(join(SRC, "tokens.css"), "utf8");
  expect(css).toMatch(/@media \(prefers-color-scheme: dark\)\s*{\s*:root:not\(\[data-theme="light"\]\)/);
  // The ring is theme-independent (the last `:root`), so it is read from the file, not a palette.
  expect(css).toMatch(/--ring:[^;]*var\(--now\)/);
});

it("keeps every text colour readable on the grounds it is drawn on", () => {
  const TEXT_ON_GROUNDS: [string, string[]][] = [
    ["--ink", ["--paper", "--surface", "--canvas"]],
    ["--ink-2", ["--paper", "--surface", "--canvas"]],
    ["--ink-3", ["--paper", "--surface", "--canvas"]],
    ["--done-ink", ["--paper", "--surface", "--done-soft"]],
    ["--now-ink", ["--paper", "--surface", "--now-soft"]],
    ["--measured-ink", ["--paper", "--surface", "--measured-soft"]],
    ["--needs-you-ink", ["--paper", "--surface", "--needs-you-soft"]],
    ["--on-action", ["--action"]],
  ];
  const failing: string[] = [];
  for (const theme of ["light", "dark"] as const) {
    const p = palette(theme);
    for (const [text, grounds] of TEXT_ON_GROUNDS) {
      for (const ground of grounds) {
        const [fg, bg] = [p.get(text), p.get(ground)];
        if (!fg || !bg) { failing.push(`${theme}: ${text} or ${ground} is not set`); continue; }
        const ratio = contrast(fg, bg);
        if (ratio < 4.5) failing.push(`${theme}: ${text} on ${ground} is ${ratio.toFixed(2)}`);
      }
    }
  }
  expect(failing).toEqual([]);
});

it("keeps retired colour names retired", () => {
  // A utility prefix or `--` is required: `dead-link` is a word, `text-link` is a token.
  const NAMES = "pea|on-pea|undecided|fault|running|link|ink-4";
  const RETIRED = new RegExp(`--(?:${NAMES}|grid-3)\\b|\\b(?:text|bg|border|fill|stroke|ring|outline|decoration|accent|caret|divide|placeholder|from|via|to)-(?:${NAMES})(?:-soft|-line)?\\b`);
  const found = sources().filter(([, text]) => RETIRED.test(text)).map(([path]) => path.slice(SRC.length + 1));
  expect(found).toEqual([]);
});

it("draws labels in the interface face, not shouted", () => {
  // **One exception, from the redesign board (#511):** the rail's control groups are captioned in
  // small capitals (FOLDERS, REVIEW), drawn once, in `RailControls`. Anywhere else is shouting.
  const shouting = sources()
    .filter(([path]) => path.endsWith(".tsx") && !path.endsWith("app/rail/RailContext.tsx"))
    .flatMap(([path, text]) => [...text.matchAll(/(["`])((?:(?!\1)[^\\]|\\.)*?)\1/gs)]
      .filter((m) => /\buppercase\b/.test(m[2]) && !/^\s*\*|\/\//.test(m[2]))
      .map(() => path.slice(SRC.length + 1)));
  expect(shouting).toEqual([]);
});

it("sizes the type roles as the boards do", () => {
  const main = readFileSync(join(SRC, "main.css"), "utf8");
  for (const [role, px] of [["hero", 32], ["title", 22], ["heading", 16], ["lede", 15],
    ["body", 14], ["secondary", 13], ["label", 12], ["brand", 17]] as const) {
    expect(main, `--text-${role}`).toMatch(new RegExp(`--text-${role}: ${px}px;`));
  }
  // Text that wears no role inherits the body's size, so the body is the body role.
  const body = main.slice(main.search(/\nbody\s*{/));
  expect(body.slice(0, body.indexOf("}"))).toMatch(/font-size:\s*var\(--text-body\);/);
});

it("rounds corners with the three named radii only", () => {
  const square = sources().filter(([, text]) =>
    // Side variants and Tailwind's own defaults too (`rounded-t-[3px]`, `rounded-l`), inline
    // `borderRadius` in pixels, and an SVG `rx` that is not the node radius.
    /\brounded-r\b|\brounded(?:-[trblse]{1,2})?-\[(?!var\(--radius-)[^\]]+\]|\brounded-[trblse]{1,2}(?![\w-])|var\(--r\)|--radius-r:|borderRadius:\s*["'`]?\d|\brx=\{(?!10\})/.test(text))
    .map(([p]) => p.slice(SRC.length + 1));
  expect(square).toEqual([]);
});

it("raises every main button", () => {
  const flat = sources().filter(([path]) => !/\.test\.tsx?$/.test(path)).flatMap(([path, text]) => [...text.matchAll(/(["`])((?:(?!\1)[^\\]|\\.)*?)\1/gs)]
    .filter((m) => /\bbg-action\b/.test(m[2]) && !/\bshadow-raise\b/.test(m[2]))
    .map(() => path.slice(SRC.length + 1)));
  expect(sources().some(([, text]) => /\bbg-action\b/.test(text))).toBe(true);
  expect(flat).toEqual([]);
});

it("draws a filled main button as the action, not as selected", () => {
  // The old link-blue primaries were `bg-[var(--link)] text-paper`; renamed to `--now`, they
  // painted a main button in the selected colour. A main button is `bg-action text-on-action`.
  const blue = sources().filter(([path]) => !/\.test\.tsx?$/.test(path)).flatMap(([path, text]) => [...text.matchAll(/(["`])((?:(?!\1)[^\\]|\\.)*?)\1/gs)]
    .filter((m) => /\bbg-(?:now|\[var\(--now\)\])(?=[\s"`]|$)/.test(m[2]) && /\btext-(?:paper|surface)\b/.test(m[2]))
    .map(() => path.slice(SRC.length + 1)));
  expect(blue).toEqual([]);
});

it("draws words in the -ink shade of a meaning, never its plain mark colour", () => {
  // The plain marks (`--done` 3.15:1, `--now` 4.19:1 on paper) fail as text on the light
  // ground; `-ink` is the shade the contrast guard above proves. A dot or a bar keeps the mark.
  const M = "done|now|needs-you|measured";
  const plain = new RegExp(
    `\\btext-(?:${M})(?![\\w-])|\\btext-\\[var\\(--(?:${M})\\)\\]|\\bcolor:\\s*["'\`]var\\(--(?:${M})\\)`);
  const found = sources().filter(([path, text]) => !/\.test\.tsx?$/.test(path) && plain.test(text))
    .map(([p]) => p.slice(SRC.length + 1));
  expect(found).toEqual([]);
});

it("sizes nothing with spacing steps 8 or 9, which are 40 and 60 px here, not Tailwind's 32 and 36", () => {
  // Walk 2026-11-17: `h-9` buttons and selects drew 60 px tall. This scale's steps 8 and 9 are
  // section gaps (main.css `--spacing-8/9`); a control's size is written in pixels.
  const wrong = sources().filter(([path]) => !/\.test\.tsx?$/.test(path)).flatMap(([path, text]) =>
    [...text.matchAll(/(?<=[\s"`])(?:h|min-h|w|size)-(?:8|9)(?=[\s"`])/g)].map((m) => `${path.slice(SRC.length + 1)}: ${m[0]}`));
  expect(sources().length).toBeGreaterThan(0);
  expect(wrong).toEqual([]);
});
