import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { get as fromWiener, post as toWiener } from "../../wiener/api/client";
import type { components as wiener } from "../../wiener/api/schema";

type RunnersPage = wiener["schemas"]["RunnersPage"];
export type Runner = wiener["schemas"]["RunnerView"];
export type Copies = wiener["schemas"]["Copies"];
export type Params = Record<string, unknown> | null;

const remembered = (draftId: string) => `comeni.runner.${draftId}`;

/** The places a run can go, from Wiener (#618): this machine first and always there. */
export function useRunners() {
  return useQuery({ queryKey: ["runners"], queryFn: () => fromWiener<RunnersPage>("/api/wiener/runners"), retry: false });
}

/** Whether a worker is here to start queued runs, asked only when `asking`: every install starts
 *  one, so this is whether it is alive now, and it changes what a page says only while runs wait.
 *  `null` when not asked, or when Redis cannot say. */
export function useWorkerHere(asking: boolean): boolean | null {
  const asked = useQuery({
    queryKey: ["workers"], enabled: asking, retry: false, refetchInterval: asking ? 10_000 : false,
    queryFn: () => fromWiener<{ present: boolean | null }>("/api/wiener/workers"),
  });
  return asking ? asked.data?.present ?? null : null;
}

/** A place a run may be sent to now: built, and its last check found nothing (or it was never
 *  checked). One with problems stays in the menu, greyed out with them. */
export const usable = (r: Runner) => !(r.problems ?? []).length;

/** The place this analysis's next run goes: the one chosen last for it, while it can still be
 *  used, else this machine. Kept by this browser. */
export function useChosenRunner(draftId: string, runners: Runner[], fallback: string) {
  const [chosen, setChosen] = useState(() => localStorage.getItem(remembered(draftId)) ?? fallback);
  const choice = runners.find((r) => r.name === chosen && usable(r)) ? chosen : fallback;
  const choose = (name: string) => { localStorage.setItem(remembered(draftId), name); setChosen(name); };
  return [choice, choose, chosen !== fallback && choice === chosen] as const;
}

/** What a run would read in place and copy on `runner`, counted by Wiener before anything is sent. */
export function useCopies(runner: Runner | undefined, params: Params) {
  return useQuery({
    queryKey: ["runner-copies", runner?.name, params],
    queryFn: () => toWiener<Copies>(`/api/wiener/runners/${encodeURIComponent(runner!.name)}/copies`, { params }),
    // This machine too when the run names cloud data (#516): whether it can read it, and how much.
    enabled: !!runner && params !== null && (runner.remote || JSON.stringify(params).includes("://")),
  });
}

