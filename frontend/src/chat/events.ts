import type { components } from "../api/schema";

type S = components["schemas"];

/** One event of a conversation, as the record sends it (`comeni_ai.agent.events`, with its
 *  `seq` and `at`). */
export type AgentEvent = S["SaidEvent"] | S["TextEvent"] | S["ThoughtEvent"] | S["ToolCallEvent"]
  | S["ToolResultEvent"] | S["CardEvent"] | S["CompactionEvent"] | S["UsageEvent"] | S["TurnEndEvent"];
export type ToolCallEvent = S["ToolCallEvent"];
export type ToolResultEvent = S["ToolResultEvent"];
export type CardEvent = S["CardEvent"];
export type TurnEndEvent = S["TurnEndEvent"];

/** Two lists of events as one, in order, each `seq` once: what the page polled and what the
 *  stream sent overlap, and either may be ahead. */
export function merged(...lists: AgentEvent[][]): AgentEvent[] {
  const bySeq = new Map<number, AgentEvent>();
  for (const list of lists) for (const event of list) bySeq.set(event.seq, event);
  return [...bySeq.values()].sort((a, b) => a.seq - b.seq);
}
