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
    body: "An API key, a model server on this computer, or a subscription sign-in. Once one answers, AI help in Build and Data works.",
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
