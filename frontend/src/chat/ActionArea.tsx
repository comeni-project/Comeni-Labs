import type { AuthoringTurn } from "../api/types";
import { AgentQuestion, type AnswerValue, type Question } from "../build/living/AgentQuestion";
import { Card } from "./Card";
import type { AgentEvent } from "./events";

/** The question the agent is waiting on: its last turn asked it, nothing was said since, and it
 *  is not working. **Only the newest question is answerable**: once the person says anything
 *  else, the agent asks again if it still needs to know. */
export function waitingQuestion(turns: AuthoringTurn[], events: AgentEvent[], working: boolean): Question | null {
  const last = turns.at(-1);
  if (working || !last || last.role !== "assistant") return null;
  const card = events.findLast((e) => e.kind === "card" && e.turn === last.seq && e.card === "question");
  if (!card || card.kind !== "card") return null;
  const body = card.body as Record<string, unknown>;
  return {
    id: String(body.id ?? ""), question: String(body.question ?? ""), shape: body.shape as Question["shape"],
    options: (body.options as string[] | undefined) ?? [], unit: String(body.unit ?? ""),
    type_id: (body.type_id as string | null | undefined) ?? null,
  };
}

type Held = { label: string; because?: string | null };
export type Permission = { seq: number; changes: Held[] };

/** The changes a turn holds for the person to allow or deny (*Ask first*), while it waits. */
export function waitingPermission(turns: AuthoringTurn[], events: AgentEvent[]): Permission | null {
  const turn = turns.findLast((t) => t.role === "assistant" && t.state === "waiting");
  if (!turn) return null;
  const card = events.findLast((e) => e.kind === "card" && e.turn === turn.seq && e.card === "permission");
  if (!card || card.kind !== "card") return null;
  const calls = ((card.body as Record<string, unknown>).calls as Held[] | undefined) ?? [];
  return { seq: turn.seq, changes: calls.map((c) => ({ label: c.label, because: c.because })) };
}

/** **What waits for the person, pinned above the composer** (audit, "Cards that wait for the
 *  person"): it stays in view however far the thread scrolls, until it is answered. */
export function ActionArea({ question, permission = null, onAnswer, onPermit }: {
  question: Question | null;
  permission?: Permission | null;
  onAnswer: (questionId: string, value: AnswerValue) => void;
  onPermit?: (seq: number, allow: boolean) => void;
}) {
  if (!question && !permission) return null;
  return (
    <div aria-label="waiting for you" className="px-[16px] pt-[10px] flex flex-col gap-[8px]">
      {permission && (
        <Card icon="question" title="Ask first: change the pipeline?" actions={<>
          <button type="button" onClick={() => onPermit?.(permission.seq, false)}
                  className="h-[28px] px-[10px] rounded-control border border-line-2 bg-surface text-[12px] font-semibold text-ink-2 cursor-pointer">
            Deny
          </button>
          <button type="button" onClick={() => onPermit?.(permission.seq, true)}
                  className="h-[28px] px-3 rounded-control border-0 bg-action text-on-action shadow-raise text-[12px] font-semibold cursor-pointer">
            Allow
          </button>
        </>}>
          <p className="m-0 text-[12.5px] text-ink-2">
            The agent wants to make {permission.changes.length === 1 ? "this change" : `these ${permission.changes.length} changes`}:
          </p>
          <ul className="m-0 p-0 flex flex-col gap-[4px]">
            {permission.changes.map((c, i) => (
              <li key={i} className="list-none flex flex-col">
                <span className="text-[12.5px] text-ink">{c.label}</span>
                {c.because && <span className="text-[11.5px] text-ink-3">{c.because}</span>}
              </li>
            ))}
          </ul>
        </Card>
      )}
      {question && (
        <Card icon="question" title="Question for you">
          <AgentQuestion question={question} onAnswer={onAnswer} bare />
        </Card>
      )}
    </div>
  );
}
