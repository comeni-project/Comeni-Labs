import type { ToolCallEvent, ToolResultEvent } from "./events";

export type Step = { call: ToolCallEvent; result?: ToolResultEvent };

/** **What a run of steps did, in one line** (audit, "A reply"): each family once, counted, in
 *  the order it first came; how long the model thought; how many steps failed. */
export function summarize(steps: Step[], thinkingMs: number): { text: string; failed: number } {
  // Each call's family comes with it, from its tool (`Toolset.shown`): how a count of it reads.
  const order: ToolCallEvent["family"][] = [];
  const counts = new Map<string, number>();
  let failed = 0;
  for (const { call, result } of steps) {
    if (result && !result.ok) failed++;
    if (!counts.has(call.family.name)) order.push(call.family);
    counts.set(call.family.name, (counts.get(call.family.name) ?? 0) + 1);
  }
  const parts = order.map((f) => {
    const n = counts.get(f.name) ?? 0;
    return n === 1 ? f.one : f.many.replace("{n}", String(n));
  });
  if (thinkingMs >= 1000) parts.push(`thought for ${Math.round(thinkingMs / 1000)}s`);
  const line = parts.join(", ");
  return { text: line ? line[0].toUpperCase() + line.slice(1) : "Worked", failed };
}
