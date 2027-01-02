import type { components } from "../api/schema";
import type { GuideId } from "../ui/guides";
import { tourAddress } from "../ui/tours";

export type FactKey = components["schemas"]["FactKey"];

/** **A line of the setup card**: its words, the server fact that ticks it (`GET /onboarding`), and
 *  where Show me goes: a guide, or a page. A new line is a new entry here; nothing switches on an
 *  id. Copy is the board's (onboarding spec). */
export type Step = {
  id: string;
  title: string;
  optional?: boolean;
  body: string;
  done: string;
  fact: FactKey;
  show: { guide: GuideId } | { to: string };
};

export const STEPS: Step[] = [
  {
    id: "data", title: "Check your data folder", fact: "data_files", show: { guide: "data-folder" },
    body: "Comeni reads your samples and references from this folder. It doesn't copy them.",
    done: "Done when the folder has at least one file.",
  },
  {
    id: "model", title: "Connect an AI model", optional: true, fact: "model", show: { guide: "set-up-a-model" },
    body: "Use an API key, a model running on this computer, or a subscription. Without one, you can still build pipelines by hand.",
    done: "Done when a connection answers.",
  },
  {
    id: "running", title: "Check where runs happen", fact: "worker", show: { guide: "where-runs-happen" },
    body: "Steps run in containers on this computer. You can add other places to run them.",
    done: "Done when this computer can start runs.",
  },
  {
    id: "registry", title: "Registry up to date", fact: "registry_newest", show: { guide: "registry-version" },
    body: "The tools Comeni builds pipelines from. Comeni checks for a newer version each time it starts.",
    done: "Done when you're on the newest version.",
  },
  {
    id: "tour", title: "Take the tour", fact: "toured_how_comeni_works",
    show: { to: tourAddress("how-comeni-works", 1, {}) ?? "/" },
    body: "A walk through the example pipeline, from picking data to reading a finished run.",
    done: "Done when you finish it.",
  },
  {
    id: "own", title: "Start your own analysis", fact: "own_analysis", show: { to: "/?new=1" },
    body: "Describe what you want to find out, start from a folder, or open a pipeline file.",
    done: "Done when you have an analysis of your own.",
  },
];
