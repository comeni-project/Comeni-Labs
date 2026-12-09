import type { AgentEvent, CardEvent, ToolCallEvent, ToolResultEvent, TurnEndEvent } from "./events";
import type { Step } from "./summary";

/** One thing drawn in an agent's turn. */
export type Node =
  | { type: "text"; key: string; text: string }
  | { type: "activity"; key: string; steps: Step[]; thinkingMs: number }
  | { type: "card"; key: string; card: CardEvent }
  | { type: "end"; key: string; end: TurnEndEvent }
  | { type: "compaction"; key: string; before: number | null; after: number | null };

/** **A turn, as it reads** (audit, "A reply"): its text in order, and each run of steps between
 *  two pieces of text folded into one activity. A step whose tool put a card is drawn as that
 *  card: the card says what happened, the step would only repeat it. */
export function turnNodes(events: AgentEvent[]): Node[] {
  const carded = new Set<string>();
  // A card follows its tool's result: that call is the card's, not a step.
  events.forEach((event, i) => {
    if (event.kind !== "card") return;
    const before = events.slice(0, i).reverse().find((e) => e.kind === "tool_result");
    if (before && before.kind === "tool_result") carded.add(before.call_id);
  });
  const results = new Map<string, ToolResultEvent>();
  for (const e of events) if (e.kind === "tool_result") results.set(e.call_id, e);

  const nodes: Node[] = [];
  let run: Extract<Node, { type: "activity" }> | null = null;
  const close = () => {
    if (run && run.steps.length > 0) nodes.push(run);
    run = null;
  };
  for (const event of events) {
    switch (event.kind) {
      case "text":
        close();
        nodes.push({ type: "text", key: `t${event.seq}`, text: event.text });
        break;
      case "thought":
        run ??= { type: "activity", key: `a${event.seq}`, steps: [], thinkingMs: 0 };
        run.thinkingMs += event.ms ?? 0;
        break;
      case "tool_call": {
        if (carded.has(event.call_id)) break;
        run ??= { type: "activity", key: `a${event.seq}`, steps: [], thinkingMs: 0 };
        run.steps.push({ call: event as ToolCallEvent, result: results.get(event.call_id) });
        break;
      }
      case "card":
        close();
        nodes.push({ type: "card", key: `c${event.seq}`, card: event });
        break;
      case "compaction":
        close();
        nodes.push({ type: "compaction", key: `k${event.seq}`, before: event.before ?? null, after: event.after ?? null });
        break;
      case "turn_end":
        close();
        nodes.push({ type: "end", key: `e${event.seq}`, end: event });
        break;
      default:
        break;
    }
  }
  close();
  return nodes;
}
