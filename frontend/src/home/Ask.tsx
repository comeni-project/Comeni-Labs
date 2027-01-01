import { type RefObject, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";

import { analysisAddress } from "../app/address";
import { Icon } from "../app/rail/icons";
import { useAiConfigured } from "./useAiConfigured";
import { useBegin } from "./useBegin";
import { useStart } from "./useStart";

const QUESTION = "What do you want to find out?";

/** The bar at the top of Home (#702, board Dashboard): a sentence, *Add a folder*, *Start*, and
 *  starters under it. It is where a new analysis starts, and says so; *+ New analysis* brings the
 *  person here through `inputRef`. A starter fills the box rather than starting, so the person can
 *  still say more.
 *
 *  The model writes a goal from the sentence, never a pipeline (door 1). Without a model the box
 *  says so and *Add a folder* still starts an analysis: Data and Build by hand need no model. */
export function Ask({ starters, inputRef }: { starters: string[]; inputRef?: RefObject<HTMLInputElement | null> }) {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState("");
  const own = useRef<HTMLInputElement>(null);
  const input = inputRef ?? own;
  const model = useAiConfigured();
  // The analysis opens on Data: the files come first, then the pipeline (demo walk, beat 1).
  const begin = useBegin((started) => navigate(analysisAddress(started.session.draft_id, "data")));
  const folder = useStart("data");
  const ready = model.configured && prompt.trim().length > 0 && !begin.isPending;
  const error = begin.error ?? folder.error;

  return (
    <div className="flex flex-col gap-3">
      <form aria-label="describe a new analysis"
            onSubmit={(e) => { e.preventDefault(); if (ready) begin.mutate({ prompt: prompt.trim() }); }}
            className="bg-surface border border-line rounded-panel flex gap-3 flex-wrap items-center min-h-[52px] pl-4 pr-[8px] py-[8px]
                       focus-within:border-now-line focus-within:shadow-[var(--ring)]">
        <input ref={input} value={prompt} onChange={(e) => setPrompt(e.target.value)}
               disabled={begin.isPending} aria-label={QUESTION}
               placeholder="Start a new analysis: what do you want to find out?"
               className="min-w-0 grow basis-[200px] bg-transparent border-0 outline-none text-[15px] text-ink placeholder:text-ink-3" />
        {/* A main button's raised edge is 3px under its face: its face is 3px shorter, tops aligned. */}
        <div className="flex items-start gap-2 shrink-0 ml-auto">
          <button type="button" onClick={() => folder.mutate()} disabled={folder.isPending}
                  className={`flex items-center gap-2 h-[36px] px-3 border-0 bg-transparent rounded-control
                              text-[13px] text-ink-2 cursor-pointer hover:bg-hover`}>
            <Icon name="data" size={15} /> Add a folder
          </button>
          <button type="submit" disabled={!ready}
                  className="h-[33px] px-[18px] border-0 rounded-button font-semibold text-[13.5px] cursor-pointer
                             bg-action text-on-action shadow-raise disabled:cursor-not-allowed disabled:opacity-40">
            {begin.isPending ? "Starting…" : "Start"}
          </button>
        </div>
      </form>
      {!model.pending && !model.configured && (
        <p className="m-0 text-[12.5px] text-ink-3">
          <Link to="/settings#models" className="text-now-ink">Set up a model</Link> to describe an
          analysis in words. <em>Add a folder</em> works without one.
        </p>
      )}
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
