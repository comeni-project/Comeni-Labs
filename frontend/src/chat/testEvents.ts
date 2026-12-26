/** Events as the record sends them, for tests. Each gets the next `seq`. */
import type { AgentEvent } from "./events";
import TOOLS from "../testing/tool-families.json";
import type { ToolCallEvent } from "./events";

type ToolFamily = ToolCallEvent["family"];

let next = 0;
const at = (s: number) => new Date(Date.UTC(2026, 11, 8, 10, 0, s)).toISOString();

export function reset(): void {
  next = 0;
}

export const said = (turn: number, text: string, s = 0): AgentEvent =>
  ({ seq: next++, at: at(s), kind: "said", turn, text, mentions: [], extra: {} });

export const text = (turn: number, words: string, s = 0): AgentEvent =>
  ({ seq: next++, at: at(s), kind: "text", turn, text: words });

/** Each tool's family and whether it writes, as the agents' toolsets say (recorded, held to
 *  them by `packages/mendel-agent/tests/test_tool_families.py`); a name no tool has is unknown. */
const facts = (name: string) => (TOOLS as Record<string, { family: ToolFamily; writes: boolean }>)[name]
  ?? { family: { name: "other", one: "used a tool", many: "used {n} tools" }, writes: false };

export const call = (turn: number, name: string, id: string, args: Record<string, unknown> = {},
  note: Record<string, unknown> = {}) =>
  ({ seq: next++, at: at(0), kind: "tool_call" as const, turn, call_id: id, name, arguments: args,
     note: { label: `did ${name}`, doing: `doing ${name}`, ...note }, ...facts(name) });

export const result = (turn: number, name: string, id: string, ok = true,
  note: Record<string, unknown> = {}, refusal: string | null = null) =>
  ({ seq: next++, at: at(0), kind: "tool_result" as const, turn, call_id: id, name, ok, view: null,
     refusal: ok ? null : (refusal ?? "MI0201: the pipeline changed"),
     note: { label: `did ${name}`, ...note } });

export const card = (turn: number, kind: string, body: Record<string, unknown>): AgentEvent =>
  ({ seq: next++, at: at(0), kind: "card", turn, card: kind, body });

export const ended = (turn: number, reason: "answered" | "asked" | "failed" | "limit" | "stopped",
  s = 0, code: string | null = null, words = ""): AgentEvent =>
  ({ seq: next++, at: at(s), kind: "turn_end", turn, reason, code, text: words });

export const thought = (turn: number, ms: number): AgentEvent =>
  ({ seq: next++, at: at(0), kind: "thought", turn, text: "", ms });
