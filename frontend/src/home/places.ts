import type { Runner } from "../analysis/run/runners";
import { phaseOf, type WienerKinds } from "../wiener/kinds";
import type { RunRow } from "./progress";

/** One meaning per colour (mix H): running, only waiting, idle, can't be used. */
export type Dot = "run" | "queue" | "idle" | "down";

/** **A place a run can go, as Home draws it**: every place alike, whatever its kind. `here` is the
 *  one that is not remote, this computer, which alone can say how busy the machine is. */
export type Place = {
  name: string;
  label: string;
  /** *cloud · eu-west-1*, from the runner's own words. */
  detail: string;
  here: boolean;
  live: RunRow[];
  waiting: RunRow[];
  words: string;
  dot: Dot;
};

const runs = (n: number) => `${n} ${n === 1 ? "run" : "runs"}`;

/** Every runner, in Wiener's order, then any place a run names that is no longer set up. */
export function placesOf(runners: Runner[], board: RunRow[], kinds: WienerKinds | undefined): Place[] {
  const going = board.filter((r) => phaseOf(kinds, r.phase)?.ended === false);
  const named = new Map<string, { label: string; detail: string; here: boolean; problems: string[] }>(
    runners.map((r) => [r.name, { label: r.label, detail: r.detail, here: !r.remote, problems: r.problems ?? [] }]));
  for (const r of going) {
    if (!named.has(r.runner)) named.set(r.runner, { label: r.runner, detail: "", here: false, problems: [] });
  }
  return [...named].map(([name, place]) => {
    const mine = going.filter((r) => r.runner === name);
    const live = mine.filter((r) => phaseOf(kinds, r.phase)?.tone === "happening");
    // In the order they will start: the worker claims a place's oldest queued run first.
    const waiting = mine.filter((r) => phaseOf(kinds, r.phase)?.tone !== "happening")
      .sort((a, b) => a.submitted_at.localeCompare(b.submitted_at));
    const dot: Dot = place.problems.length ? "down" : live.length ? "run" : waiting.length ? "queue" : "idle";
    const words = place.problems.length ? "Can't be used"
      : live.length && waiting.length ? `${runs(live.length)} · ${waiting.length} waiting`
      : live.length ? runs(live.length)
      : waiting.length ? `${runs(waiting.length)} waiting` : "Idle";
    return { name, label: place.label, detail: place.detail, here: place.here, live, waiting, words, dot };
  });
}

/** *Next in the queue*, *2nd in the queue*, *21st in the queue*. */
export function inQueue(n: number): string {
  if (n === 1) return "Next in the queue";
  const teen = n % 100 >= 11 && n % 100 <= 13;
  const suffix = teen ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
  return `${n}${suffix} in the queue`;
}
