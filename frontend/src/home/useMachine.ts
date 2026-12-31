import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { get } from "../api/client";
import type { components } from "../api/schema";

export type Machine = components["schemas"]["Machine"];
export type Sample = { at_ms: number; cpu: number; memory: number };

const WINDOW_MS = 10 * 60_000;

/** The samples still inside the last ten minutes, with the new one added. */
export function kept(samples: Sample[], next: Sample): Sample[] {
  return [...samples.filter((s) => s.at_ms > next.at_ms - WINDOW_MS), next];
}

/** **This computer, live**: what it has now, read every few seconds, and the last ten minutes of
 *  CPU and memory as this page has seen them. The machine keeps no history; the page does. */
export function useMachine() {
  const machine = useQuery({
    queryKey: ["machine"],
    queryFn: () => get<Machine>("/data/machine"),
    refetchInterval: 3_000,
    retry: false,
  });
  const [history, setHistory] = useState<Sample[]>([]);
  const { data, dataUpdatedAt } = machine;
  useEffect(() => {
    if (!data) return;
    setHistory((h) => kept(h, { at_ms: dataUpdatedAt, cpu: data.busy,
                                memory: Math.max(0, data.memory_gb - data.memory_free_gb) }));
  }, [data, dataUpdatedAt]);
  return { now: data, history };
}
