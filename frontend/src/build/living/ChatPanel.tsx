import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import type { AuthoringSession } from "../../api/types";
import { ActionArea, waitingPermission, waitingQuestion } from "../../chat/ActionArea";
import { Chat } from "../../chat/Chat";
import type { AgentEvent } from "../../chat/events";
import { useAgentStream } from "../../chat/useAgentStream";
import type { AnswerValue } from "./AgentQuestion";
import { Input, type Mentionable } from "../../chat/Input";
import { Queue, waiting } from "../../chat/Queue";

/** **One conversation beside the canvas** (#463): the agent's thread, and the composer, never
 *  locked. A step's tools open beside the step on the canvas (#499), never over the thread.
 *
 *  **The rail's height is the layout's, never its content's** (`--rail-h` in `main.css`): the
 *  thread scrolls inside it, so a reply landing does not push the page or the canvas around. */
export function ChatPanel({
  session, sending, composer, onCompose, onSay, onStop, onWithdraw, onRevoke, onPermit, onMode, onAnswer, onRetry, notices,
  onStep, embedded = false,
}: {
  session: AuthoringSession;
  sending: string[];
  composer: string;
  onCompose: (text: string) => void;
  onSay: (text: string, mentions?: string[]) => void;
  /** Stop the agent's turn at its next step. */
  onStop?: () => void;
  /** Take back a message still waiting for its answer. */
  onWithdraw?: (seq: number, text: string) => void;
  /** Take back changes a turn made. */
  onRevoke?: (revisions: string[], since: number) => void;
  /** Allow or deny the changes a waiting turn holds (Ask first). */
  onPermit?: (seq: number, allow: boolean) => void;
  /** Whether the agent asks before it changes the pipeline. */
  onMode?: (mode: "review_after" | "ask_first") => void;
  onAnswer: (questionId: string, value: AnswerValue) => void;
  onRetry: (seq: number) => void;
  notices: React.ReactNode;
  /** Show a step an answer used. */
  onStep?: (node: string) => void;
  /** Drawn inside another page (the pipeline file's AI panel): no frame of its own. */
  embedded?: boolean;
}) {
  // **Follow the newest line, unless the person scrolled up to read.**
  const scroller = useRef<HTMLDivElement>(null);
  const pinned = useRef(true);
  const client = useQueryClient();
  const { events, streaming } = useAgentStream(session.id, (session.events ?? []) as AgentEvent[], {
    knownTurns: session.turns.map((t) => t.seq),
    onUnknownTurn: () => void client.invalidateQueries({ queryKey: ["authoring", session.id] }),
  });
  // Messages waiting their turn are drawn above the input, not in the thread.
  const queued = waiting(session.turns);
  const behind = new Set(queued.flatMap((t) => [t.seq, t.seq + 1]));
  const shown = session.turns.filter((t) => !behind.has(t.seq));
  const growing = Object.values(streaming).reduce((n, t) => n + t.length, 0);
  const size = `${session.turns.length}:${events.length}:${growing}:${sending.length}`;
  useEffect(() => {
    const el = scroller.current;
    if (el && pinned.current) el.scrollTop = el.scrollHeight;
  }, [size]);

  return (
    <section aria-label={embedded ? "the conversation" : "build panel"}
             className={embedded ? "flex flex-col min-h-0 h-full overflow-hidden"
               : "living-rail flex flex-col min-h-0 ml-[8px] mr-[28px] mt-[4px] mb-[24px] rounded-panel border border-line overflow-hidden"}
             style={{ background: "var(--surface)", height: embedded ? undefined : "var(--rail-h)" }}>
      {notices}
      <div ref={scroller} data-testid="thread-scroll" className="flex-1 min-h-0 px-4 pt-4 pb-4"
           style={{ overflowY: "auto", overflowAnchor: "none" }}
           onScroll={(e) => {
             const el = e.currentTarget;
             pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 48;
           }}>
        {session.turns.length === 0 && sending.length === 0 ? (
          <p className="m-0 text-[13px] text-ink-2">
            Say what you have and what you want — for example, “12 paired RNA-seq samples and a
            human genome; I want gene counts”.
          </p>
        ) : (
          <Chat turns={shown} events={events} streaming={streaming}
                sending={sending} onRetry={onRetry} onStep={onStep} onRevoke={onRevoke}
                revocable={session.revocable ?? []} />
        )}
      </div>
      <ActionArea question={waitingQuestion(session.turns, events, session.working)}
                  permission={waitingPermission(session.turns, events)} onAnswer={onAnswer} onPermit={onPermit} />
      <Queue messages={queued} onWithdraw={(seq, text) => onWithdraw?.(seq, text)} onSendNow={() => onStop?.()} />
      <div className="px-[16px] pt-[8px] pb-[16px] border-t" style={{ borderColor: "var(--line)" }}>
        <Input value={composer} onChange={onCompose} onSend={onSay} onStop={() => onStop?.()}
               working={session.working} disabled={session.retired} model={session.model ?? null}
               usage={lastUsage(events)} mentionable={mentionable(session)}
               mode={onMode ? session.mode ?? "review_after" : undefined} onMode={onMode}
               placeholder={session.working
                 ? "Say more while it works · it reads this next" : "Ask anything · @ to point at a step · Enter to send"} />
      </div>
    </section>
  );
}

/** The last model call's tokens, and the model's window when known: what the context ring shows.
 *  **A compaction since then is the new size**: the ring drops to it rather than keeping the
 *  reading from before it. */
export function lastUsage(events: AgentEvent[]): { input: number; window: number | null } | null {
  const used = events.findLast((e) => e.kind === "usage");
  if (!used || used.kind !== "usage" || !used.input) return null;
  const compacted = events.findLast((e) => e.kind === "compaction");
  if (compacted && compacted.kind === "compaction" && compacted.seq > used.seq && compacted.after != null) {
    return { input: compacted.after, window: used.window ?? null };
  }
  return { input: used.input, window: used.window ?? null };
}

/** What `@` can point at: the pipeline's steps, and each step's settings. Ids only. */
function mentionable(session: AuthoringSession): Mentionable[] {
  return (session.canvas?.steps ?? []).flatMap((step) => [
    { id: step.id, label: step.id.toUpperCase(), hint: "step" },
    ...step.settings.map((s) => ({ id: `${step.id}.${s.name}`, label: s.name, hint: `${step.id.toUpperCase()} setting` })),
  ]);
}
