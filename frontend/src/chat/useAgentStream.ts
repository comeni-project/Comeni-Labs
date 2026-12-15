import { useEffect, useMemo, useRef, useState } from "react";

import { merged, type AgentEvent } from "./events";

/** **The conversation as it happens** (step 2 of the agent rework): the events the page read,
 *  with what the stream sends added once by `seq`, and each turn's text as the model writes it.
 *  A turn's streamed text is dropped once its whole `text` event is here, from either side.
 *  When the stream drops, the browser reconnects on its own; meanwhile the page's own polling of
 *  the session keeps the record coming, so nothing waits on the stream. */
export function useAgentStream(sessionId: string, recorded: AgentEvent[], options: {
  /** The turns the page lists, from its read of the session. */
  knownTurns?: number[];
  /** A live event belongs to a turn the page does not list (another tab, the engine, the
   *  Console spoke): read the session again. */
  onUnknownTurn?: () => void;
  /** Where the conversation is followed, when it is not a build session's (the forge's). */
  streamPath?: string;
} = {}) {
  const known = useRef<Set<number> | null>(null);
  known.current = options.knownTurns ? new Set(options.knownTurns) : null;
  const unknown = useRef(options.onUnknownTurn);
  unknown.current = options.onUnknownTurn;
  const [live, setLive] = useState<AgentEvent[]>([]);
  const [pieces, setPieces] = useState<Record<number, string>>({});
  const [connected, setConnected] = useState(false);
  // The stream opens once per session, after what the page had then.
  const after = useRef(recorded.at(-1)?.seq ?? -1);

  useEffect(() => {
    if (typeof EventSource === "undefined") return undefined;
    const base = options.streamPath ?? `/api/pipeline/authoring/${sessionId}/events/stream`;
    const source = new EventSource(`${base}?after=${after.current}`);
    source.onmessage = (message) => {
      setConnected(true);
      const event = JSON.parse(message.data) as AgentEvent;
      setLive((had) => (had.some((e) => e.seq === event.seq) ? had : [...had, event]));
      if (known.current && !known.current.has(event.turn)) {
        known.current.add(event.turn);
        unknown.current?.();
      }
    };
    source.addEventListener("delta", (message) => {
      setConnected(true);
      const { turn, delta } = JSON.parse((message as MessageEvent).data) as { turn: number; delta: string };
      setPieces((had) => ({ ...had, [turn]: (had[turn] ?? "") + delta }));
    });
    source.addEventListener("idle", () => setConnected(true));
    source.onerror = () => setConnected(false);
    return () => source.close();
  }, [sessionId]);

  // **The record is the truth up to its last event** (final review): a live event at or before
  // it that the record lacks was deleted (a retried or withdrawn turn), and one it has is
  // replaced by the record's copy. Only what the record has not reached yet comes from live.
  const events = useMemo(() => {
    const top = recorded.reduce((most, e) => Math.max(most, e.seq), -1);
    return merged(live.filter((e) => e.seq > top), recorded);
  }, [recorded, live]);
  // **Pieces of a turn whose next text has landed are that text**: drop them. The last text of
  // each turn is remembered, so pieces of a later model call in the same turn are kept until
  // their own text lands.
  const textTurns = useMemo(() => {
    const out = new Map<number, number>();
    for (const e of events) if (e.kind === "text") out.set(e.turn, e.seq);
    return out;
  }, [events]);
  const seenText = useRef(new Map<number, number>());
  useEffect(() => {
    let changed = false;
    const next = { ...pieces };
    for (const [turn, seq] of textTurns) {
      if (seenText.current.get(turn) !== seq && next[turn] !== undefined) {
        delete next[turn];
        changed = true;
      }
      seenText.current.set(turn, seq);
    }
    if (changed) setPieces(next);
  }, [textTurns, pieces]);

  return { events, streaming: pieces, connected };
}
