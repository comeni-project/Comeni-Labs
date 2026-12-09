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

/** **What waits for the person, pinned above the composer** (audit, "Cards that wait for the
 *  person"): it stays in view however far the thread scrolls, until it is answered. */
export function ActionArea({ question, onAnswer }: {
  question: Question | null;
  onAnswer: (questionId: string, value: AnswerValue) => void;
}) {
  if (!question) return null;
  return (
    <div aria-label="waiting for you" className="px-[16px] pt-[10px]">
      <Card icon="question" title="Question for you">
        <AgentQuestion question={question} onAnswer={onAnswer} bare />
      </Card>
    </div>
  );
}
