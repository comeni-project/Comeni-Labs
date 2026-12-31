import { type Server, useLastSweep } from "./usePreferences";

/** What each category is called when counted (Part H). Working files of either outcome are
 *  one thing to a reader: folders that went. */
const SWEPT: [string[], string, string][] = [
  [["work_succeeded", "work_failed"], "working folder", "working folders"],
  [["runs"], "run", "runs"],
  [["model_replies"], "reply", "replies"],
  [["drafts"], "draft", "drafts"],
];

/** *Last cleared 12 Oct: 3 working folders, 41 replies* — the line that says the limits above
 *  are being kept, read from the server that keeps them. */
export function LastCleared({ served }: { served: Server }) {
  const last = useLastSweep(served, true);
  if (last.isPending || last.error) return null;
  const sweep = last.data;
  let words: string;
  if (!sweep) {
    words = "Not run yet.";
  } else {
    const day = new Date(sweep.ran_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
    const parts = SWEPT
      .map(([keys, one, many]) => {
        const n = keys.reduce((sum, k) => sum + (sweep.removed[k] ?? 0), 0);
        return n > 0 ? `${n} ${n === 1 ? one : many}` : null;
      })
      .filter(Boolean);
    words = `Last cleared ${day}: ${parts.length ? parts.join(", ") : "nothing was due"}.`;
  }
  return (
    <p data-testid="last-cleared" className="mt-[6px] mb-0 text-secondary text-ink-3">{words}</p>
  );
}
