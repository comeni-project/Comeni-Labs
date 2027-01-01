import { useQuery } from "@tanstack/react-query";

import { useOnboardingAnswer } from "../onboarding/useOnboarding";
import { get as fromWiener } from "../wiener/api/client";
import type { Guide } from "./guides";

/** What a stop's page may name: the example analysis, and its latest run. */
export type TourContext = { example?: string; exampleRun?: string };

/** **A stop of a tour**: a guide (page, target, words), and optionally what it waits for or does.
 *  `page` may name `{example}` and `{exampleRun}`; a stop whose page cannot be filled is skipped.
 *  `act`: the stop moves on when its own target is clicked (a beacon marks it). `next`: the Next
 *  button's words, and work it does first (opening the example), which may fill the context. */
export type Stop = Guide & {
  act?: { target: string; label: string };
  tryIt?: string;
  next?: { label: string; run?: () => Promise<TourContext> };
};

export type Tour = { id: string; title: string; stops: Stop[] };

/** **Every tour**, by id. A new tour, or a new stop, is a new entry here. */
export const TOURS: Record<string, Tour> = {};

/** **A stop's address**: its page filled from the context, with `?tour=` and `?stop=` (1-based)
 *  added to whatever query the page names. `null` when the page names a value the context lacks. */
export function tourAddress(id: string, stop: number, context: TourContext): string | null {
  const found = TOURS[id]?.stops[stop - 1];
  if (!found) return null;
  let missing = false;
  const page = found.page.replace(/\{(example|exampleRun)\}/g, (_, key: keyof TourContext) => {
    const value = context[key];
    if (!value) missing = true;
    return value ?? "";
  });
  if (missing) return null;
  const [path, query = ""] = page.split("?");
  const params = new URLSearchParams(query);
  params.set("tour", id);
  params.set("stop", String(stop));
  return `${path}?${params.toString()}`;
}

/** **The context the tours fill pages from**: the example the tour opened, and its latest run;
 *  `ready` once both answers are in, so a stop is never counted before its page can be known. */
export function useTourContext(): TourContext & { ready: boolean } {
  const answer = useOnboardingAnswer();
  const example = answer.data?.example ?? undefined;
  const latest = useQuery({
    queryKey: ["runs", "latest", [example]],
    queryFn: () => fromWiener<{ latest: Record<string, { id: string }> }>(`/api/runs/latest?analyses=${example}`),
    enabled: !!example,
    retry: false,
  });
  const ready = !answer.isPending && (!example || !latest.isPending);
  return { example, exampleRun: example ? latest.data?.latest[example]?.id : undefined, ready };
}
