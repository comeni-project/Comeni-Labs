import { type RefObject, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { analysisAddress } from "../app/address";
import { useAiConfigured } from "./useAiConfigured";
import { useBegin } from "./useBegin";
import { GuideLink } from "../ui/GuideLayer";

const QUESTION = "What do you want to find out?";

/** The bar at the top of Home (#702, board Dashboard): a sentence and *Start*, and
 *  starters under it. It is where a new analysis starts, and says so; *+ New analysis* brings the
 *  person here through `inputRef`. A starter fills the box rather than starting, so the person can
 *  still say more.
 *
 *  The model writes a goal from the sentence, never a pipeline (door 1). Without a model the box
 *  says so and points to *New analysis*, whose folder start needs no model. */
export function Ask({ starters, inputRef }: { starters: string[]; inputRef?: RefObject<HTMLInputElement | null> }) {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState("");
  const own = useRef<HTMLInputElement>(null);
  const input = inputRef ?? own;
  const model = useAiConfigured();
  // The analysis opens on Data: the files come first, then the pipeline (demo walk, beat 1).
  const begin = useBegin((started) => navigate(analysisAddress(started.session.draft_id, "data")));
  const ready = model.configured && prompt.trim().length > 0 && !begin.isPending;
  const error = begin.error;

  return (
    <div className="flex flex-col gap-3">
      <form aria-label="describe a new analysis"
            onSubmit={(e) => { e.preventDefault(); if (ready) begin.mutate({ prompt: prompt.trim() }); }}
            className="bg-surface border border-line rounded-panel flex gap-3 flex-wrap items-center min-h-[52px] pl-4 pr-[8px] py-[8px]
                       focus-within:border-now-line focus-within:shadow-[var(--ring)]">
        {/* Without a model, a sentence that wraps (a placeholder cannot), beside its door. */}
        {!model.pending && !model.configured ? (
          <span className="min-w-0 grow basis-[200px] text-[15px] text-ink-3">Describing an analysis in words needs a model.</span>
        ) : (
        <input ref={input} value={prompt} onChange={(e) => setPrompt(e.target.value)}
               disabled={begin.isPending || (!model.pending && !model.configured)} aria-label={QUESTION}
               placeholder={!model.pending && !model.configured ? "Describing an analysis in words needs a model"
                 : "Start a new analysis: what do you want to find out?"}
               className="min-w-0 grow basis-[200px] bg-transparent border-0 outline-none text-[15px] text-ink placeholder:text-ink-3" />
        )}
        <div className="flex items-center shrink-0 ml-auto">
          {!model.pending && !model.configured ? (
            <GuideLink guide="set-up-a-model"
                  className="h-[36px] flex items-center px-4 rounded-button border border-line-2 bg-surface text-[13px]
                             font-semibold text-ink no-underline hover:bg-hover">Set up a model</GuideLink>
          ) : (
          <button type="submit" disabled={!ready}
                  className="h-[33px] px-[18px] border-0 rounded-button font-semibold text-[13.5px] cursor-pointer
                             bg-action text-on-action shadow-raise disabled:cursor-not-allowed disabled:opacity-40">
            {begin.isPending ? "Starting…" : "Start"}
          </button>
          )}
        </div>
      </form>
      {error && <p role="alert" className="m-0 text-[12.5px] text-needs-you-ink">{error.message}</p>}
      <ul aria-label="Starters" className="list-none m-0 p-0 flex flex-wrap gap-2">
        {starters.map((s) => (
          <li key={s}>
            <button type="button" onClick={() => { setPrompt(s); input.current?.focus(); }}
                    className="px-[14px] py-[6px] rounded-full border border-line bg-surface text-[13px] text-ink-2
                               cursor-pointer hover:bg-hover hover:text-ink">
              {s}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
