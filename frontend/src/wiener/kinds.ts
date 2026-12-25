/** Wiener's kinds and their words, served (`GET /api/wiener/kinds`, audit 4, X7). The browser
 *  keeps no phase table: it asks here for a phase's words, its tone and whether it has ended. */
import { useQuery } from "@tanstack/react-query";

import { get } from "./api/client";
import type { components } from "./api/schema";

export type WienerKinds = components["schemas"]["WienerKinds"];
export type PhaseView = components["schemas"]["PhaseView"];
export type RunPhase = PhaseView["phase"];

export const KINDS_KEY = ["wiener", "kinds"] as const;

export function readKinds(): Promise<WienerKinds> {
  return get<WienerKinds>("/api/wiener/kinds");
}

/** Read once: a vocabulary changes only with a release. */
export function useWienerKinds() {
  // Retried as any query is: one failed read must not leave every phase without words.
  return useQuery({ queryKey: KINDS_KEY, queryFn: readKinds, staleTime: Infinity });
}

export function phaseOf(kinds: WienerKinds | undefined, phase: string): PhaseView | undefined {
  return kinds?.phases.find((p) => p.phase === phase);
}

/** Whether a phase has ended; `false` until the kinds load, so a live view keeps polling. */
export function hasEnded(kinds: WienerKinds | undefined, phase: string): boolean {
  return phaseOf(kinds, phase)?.ended ?? false;
}

/** A phase's words: *Starting*, *Went wrong*. Empty until the kinds load: never the raw id. */
export function wordsOf(kinds: WienerKinds | undefined, phase: string): string {
  return phaseOf(kinds, phase)?.words ?? "";
}
