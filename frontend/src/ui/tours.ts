import { useQuery } from "@tanstack/react-query";
import type { ComponentType, ReactNode } from "react";

import { post } from "../api/client";
import { RunExampleStop } from "../onboarding/RunExample";

import { useOnboardingAnswer } from "../onboarding/useOnboarding";
import { get as fromWiener } from "../wiener/api/client";
import type { Guide } from "./guides";

/** What a stop's page may name: the example analysis, and its latest run. */
export type TourContext = { example?: string; exampleRun?: string };

/** **A stop of a tour**: a guide (page, target, words), and optionally what it waits for or does.
 *  `page` may name `{example}` and `{exampleRun}`; a stop whose page cannot be filled is skipped.
 *  `act`: the stop moves on when its own target is clicked (a beacon marks it). `next`: the Next
 *  button's words, and work it does first (opening the example), which may fill the context. */
export type Stop = Guide & {
  act?: { target: string; label: string };
  tryIt?: string;
  next?: { label: string; run?: () => Promise<TourContext> };
  /** Wraps the stop's Next or Finish (stop 7's Run the example): it may offer its own way on,
   *  calling `next` with what it made; with nowhere further to go, that finishes the tour. */
  wrap?: ComponentType<{ context: TourContext; next: (more?: TourContext) => void; children: ReactNode }>;
};

export type Tour = { id: string; title: string; stops: Stop[] };

/** **Every tour**, by id. A new tour, or a new stop, is a new entry here. Copy is the board's
 *  (onboarding spec). */
export const TOURS: Record<string, Tour> = {
  "how-comeni-works": {
    id: "how-comeni-works",
    title: "How Comeni works",
    stops: [
      { page: "/", target: "home.analyses", title: "Your analyses",
        body: "Each row is one analysis. It shows how far you've got and the latest run. The bar at the top shows what's running and queued on each place." },
      { page: "/?new=1", target: "home.new-analysis", title: "Three ways to start",
        body: "Describe what you want in words, start from a folder of data, or open a pipeline file. Describing needs a model. The tour continues with the example pipeline.",
        next: { label: "Open the example",
                run: async () => ({ example: (await post<{ draft_id: string }>("/onboarding/example", {})).draft_id }) } },
      { page: "/a/{example}/data/folders", target: "data.folders", title: "Choose the data",
        body: "Tick the folders that hold your samples. Comeni matches the files to the pipeline's inputs. It reads them where they are." },
      { page: "/a/{example}/build", target: "build.canvas", title: "The pipeline",
        body: "Each box is a step. Lines show which files go from one step to the next. The legend at the bottom shows how settled each step is.",
        act: { target: "build.step.star_align", label: "Align reads" }, tryIt: "Try it: click Align reads." },
      { page: "/a/{example}/build?step=star_align", target: "build.step-panel", title: "One step",
        body: "Here you see the tool, where its inputs come from, and its settings. If you swap the tool or change a setting, Comeni records it as your choice." },
      { page: "/a/{example}/build?view=file&step=star_align", target: "build.why", title: "Why each choice",
        body: "Every value in the pipeline file says who set it and why: a rule, you, or the AI. Here, a rule picked the aligner. Values the AI picked stay marked until someone reviews them." },
      { page: "/a/{example}/run", target: "run.problems", title: "Before a run",
        body: "Each problem has a button to fix it. The example has no data yet, so Comeni can download a small test dataset and run it here.",
        wrap: RunExampleStop },
      { page: "/a/{example}/run/{exampleRun}", target: "run.overview", title: "Reading a run",
        body: "This shows what each step used compared with this computer's cores and memory, and what the run produced. Steps, Outputs and Console are in the menu on the left. The report keeps every choice and its reason." },
    ],
  },
  "the-forge": {
    id: "the-forge",
    title: "The forge",
    stops: [
      { page: "/registry?q=dragen", target: "registry.forge-this", title: "Import a tool",
        body: "Forge this brings in a tool that isn't in your registry yet. The forge reads the tool's source and drafts a registry entry for it, tests included." },
      { page: "/forge", target: "forge.proposals", title: "Review what the forge drafted",
        body: "Proposals move from Needs you to Merged. Open one to see each field the forge filled in and why. Fix anything wrong and run the tests before you approve it." },
      { page: "/registry/releases", target: "registry.cut-release", title: "Publish a release",
        body: "Merged tools wait here until you publish a release. Releases are signed, and other installs pick them up the next time they check." },
    ],
  },
};

/** **A stop's address**: its page filled from the context, with `?tour=` and `?stop=` (1-based)
 *  added to whatever query the page names. `null` when the page names a value the context lacks. */
export function tourAddress(id: string, stop: number, context: TourContext): string | null {
  const found = TOURS[id]?.stops[stop - 1];
  if (!found) return null;
  let missing = false;
  const page = found.page.replace(/\{(example|exampleRun)\}/g, (_, key: keyof TourContext) => {
    const value = context[key];
    if (!value) missing = true;
    return value ?? "";
  });
  if (missing) return null;
  const [path, query = ""] = page.split("?");
  const params = new URLSearchParams(query);
  params.set("tour", id);
  params.set("stop", String(stop));
  return `${path}?${params.toString()}`;
}

/** **The context the tours fill pages from**: the example the tour opened, and its latest run;
 *  `ready` once both answers are in, so a stop is never counted before its page can be known. */
export function useTourContext(): TourContext & { ready: boolean } {
  const answer = useOnboardingAnswer();
  const example = answer.data?.example ?? undefined;
  const latest = useQuery({
    queryKey: ["runs", "latest", [example]],
    queryFn: () => fromWiener<{ latest: Record<string, { id: string }> }>(`/api/runs/latest?analyses=${example}`),
    enabled: !!example,
    retry: false,
  });
  const ready = !answer.isPending && (!example || !latest.isPending);
  return { example, exampleRun: example ? latest.data?.latest[example]?.id : undefined, ready };
}
