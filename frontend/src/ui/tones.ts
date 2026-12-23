/** The one table the browser keeps for a kind's look: a served tone to its colour (audit 4,
 *  X7). Every kind's words and tone come from the server; only this mapping lives here.
 *
 * **The same language the rest of the product uses** (`docs/explanation/visual-identity.md`):
 * `--done` is finished, `--now` is happening, `--needs-you` is a person is needed. A failed and a
 * lost run share `--needs-you` deliberately: both are runs somebody has to look at, and the word
 * beside the colour is what tells them apart. */
import type { components } from "../wiener/api/schema";

export type Tone = components["schemas"]["Tone"];

/** `colour` is the mark (a dot, a bar, a border); `ink` is the words, which reach 4.5:1 on the
 *  ground and on the colour's own soft tint. */
export const TONES = {
  waiting: { colour: "var(--ink-3)", ink: "var(--ink-3)" },
  happening: { colour: "var(--now)", ink: "var(--now-ink)" },
  done: { colour: "var(--done)", ink: "var(--done-ink)" },
  wrong: { colour: "var(--needs-you)", ink: "var(--needs-you-ink)" },
  stopped: { colour: "var(--ink-3)", ink: "var(--ink-3)" },
} satisfies Record<Tone, { colour: string; ink: string }>;

/** A run or step whose tone is not known yet: drawn as waiting, never as a guess. */
export const UNKNOWN = TONES.waiting;

/** A served thing's look by its tone; `UNKNOWN` until it is served. */
export function lookOf(view: { tone: Tone } | undefined): { colour: string; ink: string } {
  return view ? TONES[view.tone] : UNKNOWN;
}
