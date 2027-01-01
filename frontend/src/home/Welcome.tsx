import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { get } from "../api/client";
import { analysisAddress, DOCS_URL } from "../app/address";
import { Wordmark } from "../app/brand/Logo";
import { NoRail } from "../app/rail/RailContext";
import { Icon } from "../app/rail/icons";
import { painted, useTheme } from "../app/useTheme";
import { Backdrop } from "./Backdrop";
import { EXAMPLES } from "./examples";
import { LensButton } from "./LensButton";
import { OpenFile } from "./OpenFile";
import { useAiConfigured } from "./useAiConfigured";
import { useBegin } from "./useBegin";
import { useStart } from "./useStart";
import { useTypedExample } from "./useTypedExample";
import { GuideLink } from "../ui/GuideLayer";
import { SetupCard } from "../onboarding/SetupCard";

const QUESTION = "What do you want to find out?";

/** The first screen, before there is any analysis (#702, boards WelcomeC and WelcomeLight). The
 *  question is the headline and the box sits at the centre of the page; the logo, Settings, the
 *  theme and Help are in the top bar. No rail: there is nothing yet to move between. */
export function Welcome() {
  const navigate = useNavigate();
  const [prompt, setPrompt] = useState("");
  const [examplesOpen, setExamplesOpen] = useState(false);
  const typed = useTypedExample(prompt.length > 0);
  const model = useAiConfigured();
  const folder = useStart("data");
  const byHand = useStart("build");
  // The analysis opens on Data: the files come first, then the pipeline (demo walk, beat 1).
  const begin = useBegin((started) => navigate(analysisAddress(started.session.draft_id, "data")));
  const [theme, setTheme] = useTheme();
  const dark = painted(theme) === "dark";
  const ready = model.configured && prompt.trim().length > 0;
  const error = begin.error ?? folder.error ?? byHand.error;

  return (
    <div className="welcome relative min-h-full overflow-auto bg-paper isolate flex flex-col">
      <NoRail />
      <header className="relative flex items-center justify-between gap-4 px-7 py-[18px]">
        <Wordmark suffix="labs" height={24} />
        <nav aria-label="Comeni Labs" className="flex items-center gap-1">
          <Link to="/settings" className={CORNER}><Icon name="settings" size={15} /> Settings</Link>
          <button type="button" onClick={() => setTheme(dark ? "light" : "dark")} aria-label="Light or dark theme"
                  className={`${CORNER} w-[34px] justify-center px-0`}>
            <Icon name="moon" size={15} />
          </button>
          <a href={DOCS_URL} target="_blank" rel="noreferrer" aria-label="Help" className={`${CORNER} w-[34px] justify-center px-0`}>?</a>
        </nav>
      </header>

      <main className="relative flex-1 flex flex-col items-center justify-center gap-4 gutter pb-16">
        <h1 className="m-0 text-center text-[clamp(30px,4vw,44px)] leading-[1.1] font-semibold tracking-[-.03em] text-ink">
          {QUESTION}
        </h1>
        <p className="m-0 max-w-[560px] text-center text-[16px] leading-[1.55] text-ink-2">
          Describe it in plain words. Comeni builds a Nextflow pipeline you can check, change and run.
        </p>

        <div className="welcome-ask relative w-[min(760px,100%)] mt-5">
          <Backdrop example={EXAMPLES[typed.index]} lit={prompt.length > 0} />
          <form aria-label="describe a new analysis"
                onSubmit={(e) => { e.preventDefault(); if (ready && !begin.isPending) begin.mutate({ prompt: prompt.trim() }); }}
                className="relative bg-surface border border-line rounded-panel shadow-e3 px-6 pt-5 pb-4 flex flex-col gap-4
                           focus-within:border-now-line">
            <input value={prompt} onChange={(e) => setPrompt(e.target.value)} disabled={begin.isPending}
                   aria-label={QUESTION} placeholder={typed.text || " "}
                   className="w-full bg-transparent border-0 outline-none text-[19px] text-ink placeholder:text-ink-3" />
            <div className="flex items-center gap-2 flex-wrap">
              <button type="button" onClick={() => folder.mutate()} disabled={folder.isPending} className={CHIP}>
                <Icon name="data" size={13} /> Data folder: <span className="text-now-ink">choose</span>
              </button>
              {!model.pending && (
                <span className={`${CHIP} cursor-default`}>
                  <span aria-hidden className={`w-[7px] h-[7px] rounded-full ${model.configured ? "bg-done" : "bg-measured"}`} />
                  {model.configured ? "AI model: set up" : <>AI model: none, <GuideLink guide="set-up-a-model" className="text-now-ink">set one up</GuideLink></>}
                </span>
              )}
              <span className="flex-1" />
              <LensButton ready={ready} busy={begin.isPending} label={begin.isPending ? "Starting" : "Start building"} />
            </div>
          </form>
        </div>
        {error && <p role="alert" className="m-0 text-center text-[13px] text-needs-you-ink">{error.message}</p>}

        <button type="button" aria-expanded={examplesOpen} onClick={() => setExamplesOpen(!examplesOpen)}
                className="mt-2 flex items-center gap-[6px] border-0 bg-transparent p-1 text-[14px] text-now-ink cursor-pointer rounded-control">
          {examplesOpen ? "Hide examples" : "Not sure what to ask? See examples"}
          <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden className={`transition-transform duration-200 ${examplesOpen ? "rotate-180" : ""}`}>
            <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        {examplesOpen && (
          <ul aria-label="Examples" className="settle list-none m-0 p-0 w-[min(760px,100%)] flex flex-col gap-2">
            {EXAMPLES.map((ex) => (
              <li key={ex.question} className="bg-surface border border-line rounded-panel px-5 py-4 flex items-center gap-4 flex-wrap">
                <div className="flex-1 min-w-[260px] flex flex-col gap-1">
                  <span className="text-[12px] text-ink-3">{ex.field}</span>
                  <span className="text-[15px] font-semibold text-ink">{ex.question}</span>
                  <span className="text-[13px] text-ink-2">You give {ex.give}. You get {ex.get}.</span>
                </div>
                <button type="button" aria-label={`Use this question: ${ex.question}`}
                        onClick={() => { setPrompt(ex.question); setExamplesOpen(false); }}
                        className="px-[14px] py-[7px] rounded-full border border-line-2 bg-transparent text-[13px] text-ink cursor-pointer hover:bg-hover">
                  Use this question
                </button>
              </li>
            ))}
          </ul>
        )}

        <nav aria-label="Other ways to start" className="mt-1 flex flex-wrap justify-center gap-x-6 gap-y-2">
          <button type="button" onClick={() => byHand.mutate()} className={LINK}>Build a pipeline step by step</button>
          <OpenFile className={LINK} />
        </nav>
        <div className="w-[min(560px,100%)] mt-6"><SetupCard /></div>
      </main>

      <Status configured={model.configured} />
    </div>
  );
}

/** The line at the bottom: where things run, and what is missing, linked to Settings. */
function Status({ configured }: { configured: boolean }) {
  const machine = useQuery({ queryKey: ["machine"], queryFn: () => get<{ cpus: number }>("/data/machine"), retry: false });
  const cores = machine.data?.cpus ? ` · ${machine.data.cpus} cores` : "";
  return (
    <p className="relative m-0 px-4 pb-5 flex items-center justify-center gap-2 text-[12.5px] text-ink-3">
      <span aria-hidden className="w-[7px] h-[7px] rounded-full bg-done" />
      <Link to="/settings" className="text-ink-3 no-underline hover:text-ink">
        Running on this computer{cores}, {configured ? "ready" : "no AI model yet"}
      </Link>
    </p>
  );
}

const CORNER = `flex items-center gap-[7px] h-[34px] px-3 rounded-full border-0 bg-transparent text-[13px] text-ink-2
                no-underline cursor-pointer hover:bg-hover hover:text-ink`;
const CHIP = `flex items-center gap-[6px] px-[11px] py-[5px] rounded-full border border-line bg-transparent
              text-[12.5px] text-ink-2 cursor-pointer hover:bg-hover disabled:cursor-wait`;
const LINK = `flex items-center gap-2 border-0 bg-transparent p-1 text-[13.5px] text-ink-2 cursor-pointer hover:text-ink rounded-control`;
