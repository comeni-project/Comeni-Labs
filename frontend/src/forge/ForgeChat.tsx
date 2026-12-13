import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { get, post, remove } from "../api/client";
import type { components } from "../api/schema";
import type { AuthoringTurn } from "../api/types";
import { ActionArea, waitingPermission, waitingQuestion } from "../chat/ActionArea";
import { Chat } from "../chat/Chat";
import type { AgentEvent } from "../chat/events";
import { Input, type Mentionable } from "../chat/Input";
import { Queue, waiting } from "../chat/Queue";
import { useAgentStream } from "../chat/useAgentStream";
import { lastUsage } from "../build/living/ChatPanel";
import { Failed } from "../ui/States";
import { type Proposal, refOf } from "./api";

type Conversation = components["schemas"]["ForgeConversationView"];

/** **The chat beside a proposal** (forge plan, slice 3): the forge's agent, on the same core and
 *  the same chat as the builder's. It drafted the proposal; here the person asks why, or asks for
 *  a change, and it explains or proposes again. Its writes are proposals that wait on the page. */
export function ForgeChat({ proposal }: { proposal: Proposal }) {
  const id = proposal.id;
  const base = `/forge/proposals/${id}`;
  const client = useQueryClient();
  const talk = useQuery({
    queryKey: ["proposal", id, "conversation"],
    queryFn: () => get<Conversation>(`${base}/conversation`),
    refetchInterval: 3_000,
  });
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["proposal", id] });
  };
  const [composer, setComposer] = useState("");
  const [sending, setSending] = useState<string[]>([]);
  const say = useMutation({
    mutationFn: (input: { text: string; mentions: string[] }) => post(`${base}/messages`, input),
    onMutate: (input) => setSending((s) => [...s, input.text]),
    onSettled: (_, __, input) => { setSending((s) => s.filter((t) => t !== input.text)); refresh(); },
  });
  const verb = useMutation({
    mutationFn: ({ path, body }: { path: string; body: unknown }) => post(`${base}/${path}`, body),
    onSettled: refresh,
  });
  const withdraw = useMutation({
    mutationFn: (seq: number) => remove(`${base}/turns/${seq}`),
    onSettled: refresh,
  });
  const turns = (talk.data?.turns ?? []) as unknown as AuthoringTurn[];
  const { events, streaming } = useAgentStream(id, (talk.data?.events ?? []) as AgentEvent[], {
    knownTurns: turns.map((t) => t.seq),
    onUnknownTurn: refresh,
    streamPath: `/api${base}/events/stream`,
  });
  const scroller = useRef<HTMLDivElement>(null);
  const growing = Object.values(streaming).reduce((n, t) => n + t.length, 0);
  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [turns.length, events.length, growing, sending.length]);
  if (talk.isError) return <Failed error={talk.error} />;
  const queued = waiting(turns);
  const behind = new Set(queued.flatMap((t) => [t.seq, t.seq + 1]));
  const working = talk.data?.working ?? false;
  const mentionable: Mentionable[] = proposal.pieces.flatMap((p) => p.items.map((i) => ({
    id: `${refOf(p)}:${i.key}`, label: i.key, hint: p.id })));
  return (
    <section aria-label="The forge's chat"
             className="flex flex-col min-h-0 rounded-panel border border-line overflow-hidden bg-surface lg:sticky lg:top-4 lg:max-h-[calc(100vh-120px)]">
      <div ref={scroller} className="flex-1 min-h-[240px] px-4 pt-4 pb-4 overflow-y-auto">
        {turns.length === 0 && sending.length === 0
          ? <p className="m-0 text-[13px] text-ink-2">The forge has not said anything about this proposal yet.</p>
          : <Chat turns={turns.filter((t) => !behind.has(t.seq))} events={events} streaming={streaming}
                  sending={sending} onRetry={(seq) => verb.mutate({ path: `turns/${seq}/retry`, body: {} })} />}
      </div>
      <ActionArea question={waitingQuestion(turns, events, working)} permission={waitingPermission(turns, events)}
                  onAnswer={(_, value) => say.mutate({ text: String(value), mentions: [] })}
                  onPermit={(seq, allow) => verb.mutate({ path: `turns/${seq}/permission`, body: { allow } })} />
      <Queue messages={queued} onWithdraw={(seq) => withdraw.mutate(seq)}
             onSendNow={() => verb.mutate({ path: "stop", body: {} })} />
      <div className="px-[16px] pt-[8px] pb-[16px] border-t border-line">
        <Input value={composer} onChange={setComposer}
               onSend={(text, mentions) => { say.mutate({ text, mentions }); setComposer(""); }}
               onStop={() => verb.mutate({ path: "stop", body: {} })} working={working}
               model={null} usage={lastUsage(events)} mentionable={mentionable}
               mode={(talk.data?.mode ?? "review_after") as "review_after" | "ask_first"}
               onMode={(mode) => verb.mutate({ path: "mode", body: { mode } })}
               placeholder={working ? "Say more while it works · it reads this next"
                 : "Ask why, or ask for a change · @ to point at an item"} />
      </div>
    </section>
  );
}
