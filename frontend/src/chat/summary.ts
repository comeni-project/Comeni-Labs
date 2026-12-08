import type { ToolCallEvent, ToolResultEvent } from "./events";

export type Step = { call: ToolCallEvent; result?: ToolResultEvent };

/** Which family a tool is in, and how a count of it reads. The wording is Comeni's. */
const FAMILY: Record<string, string> = {
  read_goal: "pipeline", read_pipeline: "pipeline", what_is_needed: "pipeline",
  read_step: "step",
  read_data: "data", read_facts: "data",
  find_tools: "registry", read_rules: "registry", list_vocabulary: "registry",
  set_value: "value",
  choose_tool: "tool", exclude_tool: "tool",
  resolve: "build", compile: "compile",
};

const PHRASE: Record<string, (n: number) => string> = {
  pipeline: () => "looked at the pipeline",
  step: (n) => (n === 1 ? "read a step" : `read ${n} steps`),
  data: () => "looked at your data",
  registry: () => "checked the registry",
  value: (n) => (n === 1 ? "set a value" : `set ${n} values`),
  tool: (n) => (n === 1 ? "chose a tool" : `chose ${n} tools`),
  build: () => "built the pipeline",
  compile: () => "compiled it to Nextflow",
  change: (n) => (n === 1 ? "made a change" : `made ${n} changes`),
};

/** **What a run of steps did, in one line** (audit, "A reply"): each family once, counted, in
 *  the order it first came; how long the model thought; how many steps failed. */
export function summarize(steps: Step[], thinkingMs: number): { text: string; failed: number } {
  const order: string[] = [];
  const counts = new Map<string, number>();
  let failed = 0;
  for (const { call, result } of steps) {
    if (result && !result.ok) failed++;
    const family = FAMILY[call.name] ?? "change";
    if (!counts.has(family)) order.push(family);
    counts.set(family, (counts.get(family) ?? 0) + 1);
  }
  const parts = order.map((f) => PHRASE[f](counts.get(f) ?? 0));
  if (thinkingMs >= 1000) parts.push(`thought for ${Math.round(thinkingMs / 1000)}s`);
  const line = parts.join(", ");
  return { text: line ? line[0].toUpperCase() + line.slice(1) : "Worked", failed };
}
