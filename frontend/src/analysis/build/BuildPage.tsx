import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { post } from "../../api/client";
import { useAnalysis } from "../../app/AnalysisFrame";
import { LiveLiving } from "../../build/living/LivingBuilder";
import type { OpenedState } from "../../home/OpenFile";
import { Failed, Loading } from "../../ui/States";

/** Build, at `/a/:draft/build`: the draft's conversation and canvas. Every draft has one
 *  conversation (#395), opened once per draft, so the address never carries the session. */
export function BuildPage() {
  const { draftId } = useAnalysis();
  const [session, setSession] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  // **Once per draft**, so a re-render (or React's development double effect) never asks twice.
  const opened = useRef<string | null>(null);
  useEffect(() => {
    if (opened.current === draftId) return;
    opened.current = draftId;
    setSession(null);
    post<{ session_id: string }>(`/pipeline/drafts/${encodeURIComponent(draftId)}/session`, {})
      .then(({ session_id }) => setSession(session_id), setError);
  }, [draftId]);
  if (error) return <Failed error={error} />;
  if (!session) return <Loading what="the pipeline" />;
  return (
    <div className="flex flex-col h-full min-h-0">
      <Rebuilt />
      <div className="flex-1 min-h-0"><LiveLiving key={session} sessionId={session} /></div>
    </div>
  );
}

/** Once, after a pipeline file opened rebuilt (#521): it is not the file as saved, and why.
 *  Dismissing it clears the navigation state, so a reload does not show it again. */
function Rebuilt() {
  const { state, pathname } = useLocation() as { state: OpenedState | null; pathname: string };
  const navigate = useNavigate();
  const moved = state?.differences ?? [];
  if (!moved.length) return null;
  return (
    <section role="status" aria-label="Opened from a file"
             className="m-3 mb-0 p-3 rounded-panel border border-line bg-surface text-[13px] text-ink-2 flex gap-3">
      <div className="min-w-0 flex-1">
        <p className="m-0 text-ink font-medium">
          This file was built again with the tools on this computer, and {moved.length === 1 ? "one thing differs" : `${moved.length} things differ`}{" "}
          from what it saved. Review the pipeline, then keep it to save it anew.
        </p>
        <ul className="m-0 mt-2 pl-5 max-h-[120px] overflow-auto">
          {moved.map((line) => <li key={line}>{line}</li>)}
        </ul>
      </div>
      <button type="button" onClick={() => navigate(pathname, { replace: true, state: null })}
              className="self-start border-0 bg-transparent px-2 py-1 text-ink-2 cursor-pointer hover:text-ink rounded-control">
        Dismiss
      </button>
    </section>
  );
}
