import type { AuthoringTurn } from "../api/types";

/** The person's messages waiting behind the answer being written: each person turn whose answer
 *  is pending, except the first such, which is the one being answered now. */
export function waiting(turns: AuthoringTurn[]): AuthoringTurn[] {
  const pending = turns.filter((t) => t.role === "assistant" && t.state === "pending").map((t) => t.seq);
  const later = new Set(pending.slice(1));
  return turns.filter((t) => t.role === "person" && later.has(t.seq + 1));
}

/** **Messages waiting their turn** (audit, "Queued messages"), above the input: each can be taken
 *  back into the box, and *Send now* stops the answer being written so the next one starts. */
export function Queue({ messages, onWithdraw, onSendNow }: {
  messages: AuthoringTurn[];
  onWithdraw: (seq: number, text: string) => void;
  onSendNow: () => void;
}) {
  if (messages.length === 0) return null;
  return (
    <div className="flex flex-col gap-[6px] px-[16px] pt-[10px]">
      <div className="flex items-center gap-2 text-[11.5px] text-ink-3">
        <span className="flex-1">Sends when the agent finishes</span>
        <button type="button" onClick={onSendNow}
                className="bg-transparent border-0 p-0 text-[11.5px] font-semibold text-now-ink cursor-pointer hover:underline">
          Send now
        </button>
      </div>
      <ol aria-label="waiting to send" className="m-0 p-0 flex flex-col gap-[4px]">
        {messages.map((m) => (
          <li key={m.seq} className="list-none flex items-center gap-2 px-[10px] py-[6px] rounded-control border border-line text-[12.5px] text-ink-2"
              style={{ background: "var(--canvas)" }}>
            <span className="flex-1 truncate">{m.text}</span>
            <button type="button" aria-label={`Withdraw “${m.text}”`} title="Take it back into the box"
                    onClick={() => onWithdraw(m.seq, m.text)}
                    className="bg-transparent border-0 p-0 text-[11.5px] text-ink-3 cursor-pointer hover:text-ink">
              Withdraw
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
