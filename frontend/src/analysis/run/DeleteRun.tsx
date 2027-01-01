import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { remove } from "../../wiener/api/client";
import { hasEnded, useWienerKinds } from "../../wiener/kinds";
import { Menu } from "../../ui/Menu";


/** Delete a finished run — **permanent**, so it asks first and says what goes (Part H).
 *
 * Offered only once a run has ended: a live one is cancelled first, and the server refuses it
 * anyway with that sentence. The confirmation points at *Data retention: runs*, where the
 * installation deletes working files on its own.
 */
export function useDeleteRun(runId: string, onDone: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => remove(`/api/runs/${runId}`),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["runs"] });
      onDone();
    },
  });
}

export function DeleteRun({ runId, phase }: { runId: string; phase: string }) {
  const [asking, setAsking] = useState(false);
  const [menu, setMenu] = useState(false);
  const navigate = useNavigate();
  const send = useDeleteRun(runId, () => navigate("/runs"));
  const kinds = useWienerKinds().data;

  if (!hasEnded(kinds, phase)) return null;
  // **Delete waits in the run's menu** (audit finding 20): beside Report it weighed the same as
  // opening the report, for an act that cannot be undone.
  if (!asking) {
    return (
      <span className="relative">
        <button type="button" data-testid="delete-run" aria-label="More for this run" aria-haspopup="menu"
                aria-expanded={menu} onClick={() => setMenu(!menu)}
                className="h-[34px] w-[34px] rounded-button border border-line-2 bg-surface text-[15px] leading-none
                           text-ink-2 cursor-pointer hover:text-ink focus-visible:shadow-[var(--ring)]">
          ⋯
        </button>
        {menu && (
          <span className="absolute right-0 top-[40px] z-20">
            <Menu label="This run" items={[{ id: "delete", label: "Delete this run…", danger: true }]}
                  onChoose={() => { setMenu(false); setAsking(true); }} onClose={() => setMenu(false)} />
          </span>
        )}
      </span>
    );
  }
  return (
    <span data-testid="delete-run-confirm" className="flex flex-wrap items-center gap-2
                                                     text-secondary text-ink-2">
      <span>
        Permanent: its results, its working files and its record go with it. Limits are in{" "}
        <Link to="/settings#privacy" className="text-now-ink">
          Data retention settings
        </Link>.
      </span>
      <button type="button" data-testid="delete-run-yes" disabled={send.isPending}
              onClick={() => send.mutate()}
              className="px-[14px] py-[7px] rounded-button bg-surface border text-[13px] font-semibold cursor-pointer
                         focus-visible:shadow-[var(--ring)]"
              style={{ color: "var(--needs-you-ink)", borderColor: "var(--needs-you)" }}>
        {send.isPending ? "Deleting…" : "Delete this run"}
      </button>
      <button type="button" onClick={() => setAsking(false)}
              className="bg-transparent border-0 p-0 text-ink-3 cursor-pointer hover:text-ink">
        keep it
      </button>
      {send.error && <span role="alert" className="basis-full"
                           style={{ color: "var(--needs-you-ink)" }}>{send.error.message}</span>}
    </span>
  );
}
