import { useRef } from "react";

import type { AuthoringTurn } from "../api/types";
import { AgentQuestion, type AnswerValue } from "../build/living/AgentQuestion";
import { Secondary } from "../build/living/blocks/parts";
import { ActivityLine } from "./ActivityLine";
import type { AgentEvent, TurnEndEvent } from "./events";
import { CommandCard, Prose, Used } from "./parts";
import { turnNodes, type Node } from "./trail";

type Ask = Parameters<typeof AgentQuestion>[0]["question"];

const ENDED: Record<string, string> = {
  limit: "I stopped here: this took more steps than one turn allows. Tell me to go on, or ask me something.",
  stopped: "Stopped.",
};

/** **The conversation** (step 2 of the agent rework, after the audit's "The screen, part by
 *  part"): the person's words in a box; the agent's as plain text, growing while the model
 *  writes; each run of steps folded into one line; its cards; why a turn ended; how long it
 *  worked. Drawn from the conversation's events, never from a stage or a form. */
export function Chat({ turns, events, streaming, working, sending, onAnswer, onRetry, onStep }: {
  turns: AuthoringTurn[];
  events: AgentEvent[];
  /** Each turn's text as the model is writing it. */
  streaming: Record<number, string>;
  working: boolean;
  /** Messages sent and not yet in the record, drawn at once. */
  sending: string[];
  onAnswer: (questionId: string, value: AnswerValue) => void;
  onRetry: (seq: number) => void;
  onStep?: (node: string) => void;
}) {
  // **What was there when the page opened stays still**; a turn that arrives after fades in.
  const opened = useRef<Set<number> | null>(null);
  if (opened.current === null) opened.current = new Set(turns.map((t) => t.seq));
  const byTurn = new Map<number, AgentEvent[]>();
  for (const event of events) byTurn.set(event.turn, [...(byTurn.get(event.turn) ?? []), event]);
  // **Only the newest question is answerable**: once the person says anything after it, the
  // conversation has moved on, and the agent asks again if it still needs to know.
  const lastPerson = turns.reduce((seq, t) => (t.role === "person" ? Math.max(seq, t.seq) : seq), -1);
  return (
    <ol role="log" aria-label="conversation" className="m-0 p-0 flex flex-col gap-4">
      {turns.map((turn) => (
        <li key={turn.seq}
            className={`list-none flex flex-col${turn.role === "assistant" && !opened.current!.has(turn.seq) ? " agent-arrive" : ""}`}>
          {turn.role === "person"
            ? <Person text={turn.text} console={(byTurn.get(turn.seq) ?? []).some(
                (e) => e.kind === "said" && Boolean((e.extra as Record<string, unknown> | undefined)?.console))} />
            : <AgentTurn turn={turn} events={byTurn.get(turn.seq) ?? []} streaming={streaming[turn.seq]}
                         started={byTurn.get(turn.seq - 1)?.find((e) => e.kind === "said")?.at ?? null}
                         answerable={turn.seq > lastPerson && !working}
                         onAnswer={onAnswer} onRetry={onRetry} onStep={onStep} />}
        </li>
      ))}
      {sending.map((words, i) => (
        <li key={`sending-${i}`} className="list-none flex flex-col agent-arrive">
          <Person text={words} pending />
        </li>
      ))}
    </ol>
  );
}

function Person({ text, pending = false, console = false }: { text: string; pending?: boolean; console?: boolean }) {
  return (
    <div className="flex flex-col gap-[3px]">
      <div data-testid="person-message"
           className="px-3 py-2 rounded-panel border border-line text-[13.5px] leading-[1.55] text-ink whitespace-pre-wrap"
           style={{ background: "var(--canvas)", opacity: pending ? 0.7 : undefined }}>
        {text}
      </div>
      {console && <span className="text-[11px] text-ink-3">with what the console showed</span>}
    </div>
  );
}

function worked(from: string | null, end: TurnEndEvent | undefined): string | null {
  if (!from || !end?.at) return null;
  const seconds = Math.max(0, Math.round((Date.parse(end.at) - Date.parse(from)) / 1000));
  const minutes = Math.floor(seconds / 60);
  return minutes > 0 ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

function AgentTurn({ turn, events, streaming, started, answerable, onAnswer, onRetry, onStep }: {
  turn: AuthoringTurn;
  events: AgentEvent[];
  streaming?: string;
  started: string | null;
  answerable: boolean;
  onAnswer: (questionId: string, value: AnswerValue) => void;
  onRetry: (seq: number) => void;
  onStep?: (node: string) => void;
}) {
  const live = turn.state === "pending";
  const nodes = turnNodes(events);
  const last = nodes.at(-1);
  const running = last?.type === "activity" && last.steps.some((s) => s.result === undefined);
  const end = nodes.find((n): n is Extract<Node, { type: "end" }> => n.type === "end")?.end;
  const answered = nodes.some((n) => n.type === "text");
  const touched = [...new Set(nodes.flatMap((n) => n.type === "activity"
    ? n.steps.flatMap((s) => {
      const node = (s.result?.note as Record<string, unknown> | undefined)?.node;
      return s.result?.ok && typeof node === "string" ? [node] : [];
    }) : []))];
  const took = worked(started, end);
  return (
    <div className="flex flex-col gap-[10px] min-w-0">
      {nodes.map((node, i) => {
        switch (node.type) {
          case "text":
            return <Prose key={node.key} text={node.text} />;
          case "activity":
            return <ActivityLine key={node.key} steps={node.steps} thinkingMs={node.thinkingMs}
                                 live={live && i === nodes.length - 1} onStep={onStep} />;
          case "card":
            return <TurnCard key={node.key} kind={node.card.card} body={node.card.body} answerable={answerable}
                             onAnswer={onAnswer} />;
          case "end":
            return <Ending key={node.key} end={node.end} />;
          default:
            return null;
        }
      })}
      {streaming && <Prose text={streaming} />}
      {live && !running && !streaming && (
        <p role="status" aria-label="working" className="m-0 flex items-center gap-2 text-[12px] text-ink-2">
          <span aria-hidden className="agent-pulse shrink-0 w-[6px] h-[6px] rounded-full" style={{ background: "var(--now)" }} />
          Thinking…
        </p>
      )}
      {!live && answered && <Used steps={touched} onStep={onStep} />}
      {turn.state === "failed" && (
        <span className="self-start"><Secondary onClick={() => onRetry(turn.seq)}>Retry</Secondary></span>
      )}
      {!live && took && <span className="text-[11.5px] text-ink-3">Worked for {took}</span>}
    </div>
  );
}

function Ending({ end }: { end: TurnEndEvent }) {
  if (end.reason === "answered" || end.reason === "asked") return null;
  const failed = end.reason === "failed";
  return (
    <p role={failed ? "alert" : undefined} className="m-0 text-[12.5px] text-ink-2">
      {end.text || ENDED[end.reason] || "Something went wrong. Try again."}
      {end.code && <span className="ml-2 font-data text-[10px] text-ink-3">{end.code}</span>}
    </p>
  );
}

/** A card a tool put on the screen, by its kind. */
function TurnCard({ kind, body, answerable, onAnswer }: {
  kind: string;
  body: Record<string, unknown>;
  answerable: boolean;
  onAnswer: (questionId: string, value: AnswerValue) => void;
}) {
  if (kind === "question") {
    const question: Ask = {
      id: `ask-${String(body.id)}`, kind: "ask", question_id: String(body.id ?? ""),
      question: String(body.question ?? ""), shape: body.shape as Ask["shape"],
      options: (body.options as string[] | undefined) ?? [], unit: String(body.unit ?? ""),
      type_id: (body.type_id as string | null | undefined) ?? null,
    };
    return answerable
      ? <AgentQuestion question={question} onAnswer={onAnswer} />
      : <p className="m-0 text-[12.5px] text-ink-3">Asked: {question.question}</p>;
  }
  if (kind === "command") {
    return <CommandCard command={String(body.command ?? "")} readOnly={Boolean(body.read_only)}
                        because={String(body.because ?? "")} />;
  }
  return null;
}
