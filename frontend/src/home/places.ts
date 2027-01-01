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


/** Every place to run, in Wiener's order. A run waiting or going is always on one of them: a place
 *  with such a run cannot be removed, and the database holds every run to its place. */
export function placesOf(runners: Runner[], board: RunRow[], kinds: WienerKinds | undefined): Place[] {
  const going = board.filter((r) => phaseOf(kinds, r.phase)?.ended === false);
  const named = new Map<string, { label: string; detail: string; here: boolean; problems: string[] }>(
    runners.map((r) => [r.name, { label: r.label, detail: r.detail, here: !r.remote, problems: r.problems ?? [] }]));
  return [...named].map(([name, place]) => {
    const mine = going.filter((r) => r.runner === name);
    const live = mine.filter((r) => phaseOf(kinds, r.phase)?.tone === "happening");
    // In the order they will start: the worker claims a place's oldest queued run first.
    const waiting = mine.filter((r) => phaseOf(kinds, r.phase)?.tone !== "happening")
      .sort((a, b) => a.submitted_at.localeCompare(b.submitted_at));
    const dot: Dot = place.problems.length ? "down" : live.length ? "run" : waiting.length ? "queue" : "idle";
    // Running and queued counted apart (audit finding 8): "Running 4" counted the queued too.
    const words = place.problems.length ? "Can't be used"
      : live.length && waiting.length ? `${live.length} running · ${waiting.length} queued`
      : live.length ? `${live.length} running`
      : waiting.length ? `${waiting.length} queued` : "Idle";
    return { name, label: place.label, detail: place.detail, here: place.here, live, waiting, words, dot };
  });
}

/** **A run's place in the queue**, as what is ahead of it: *Next to start*, *1 ahead*, never
 *  *1st* or *2nd* (board row 10). `n` counts from 1. */
export function inQueue(n: number): string {
  return n <= 1 ? "Next to start" : `${n - 1} ahead`;
}
