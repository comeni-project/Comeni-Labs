/** **Guides** (usability part 5): a place in the app to point a person at, and what to say there.
 *  A guide is data: its page, its target (a `data-guide` on that page; every settings row is one by
 *  its key), a title and a body. `GuideLayer` shows whichever `?guide=` names. A new guide is a new
 *  entry here, never a new mechanism. */
export type Guide = { page: string; target: string; title: string; body: string };

export const GUIDES = {
  "set-up-a-model": {
    page: "/settings",
    target: "models.connections",
    title: "Add a connection here",
    body: "Add an API key, a model running on this computer, or a subscription sign-in. AI help in Build and Data works once one connects.",
  },
  "data-folder": {
    page: "/settings",
    target: "system.data_folders",
    title: "Your data folder",
    body: "Comeni reads your files from here. It doesn't copy them. The folder is set when Comeni is installed, with the ‑‑data option.",
  },
  "where-runs-happen": {
    page: "/settings",
    target: "running.runners",
    title: "Where runs happen",
    body: "Ready means Comeni can reach Docker, so steps can run on this computer. To run them somewhere else, add a place.",
  },
  "forge-token": {
    page: "/settings",
    target: "publishing.github_token",
    title: "Add the forge's GitHub token",
    body: "The forge uses this token to open pull requests and publish releases. Press Check to see if GitHub accepts it.",
  },
  "registry-repository": {
    page: "/settings",
    target: "publishing.repository",
    title: "Set the registry repository",
    body: "The forge sends new tools to this repository as pull requests. Releases are published from here too.",
  },
  "registry-version": {
    page: "/registry/versions",
    target: "registry.versions",
    title: "The tools new pipelines use",
    body: "Comeni checks for a newer version each time it starts and when you open the Registry. Pipelines you've already built keep the version they were built with.",
  },
} satisfies Record<string, Guide>;

export type GuideId = keyof typeof GUIDES;

/** **The only way to link to a guide**: its page with `?guide=`, where to come back to, and the
 *  target's section as the hash so the page opens there. */
export function guideAddress(id: GuideId, from?: string): string {
  const guide: Guide = GUIDES[id];
  const query = new URLSearchParams({ guide: id, ...(from ? { from } : {}) });
  return `${guide.page}?${query.toString()}#${guide.target.split(".")[0]}`;
}
