import type { ReactNode } from "react";
import { Link } from "react-router";

import { analysisAddress } from "../app/address";
import { ago } from "../format";
import { useMenu } from "../preferences/usePreferences";
import { phaseOf, type WienerKinds } from "../wiener/kinds";
import type { Draft, Reason, RunRow } from "./progress";

const WEEK_MS = 7 * 86_400_000;

export type Needing = { draft: Draft; reasons: Reason[] };

/** **The right column when nothing is selected** (mix H): what needs you, new results, updates and
 *  what happened, in that order. *Needs you* always shows, saying so when nothing does; the others
 *  shrink to one line when empty, so the column keeps its shape. */
export function Overview({ needing, drafts, runs, kinds, now = Date.now() }: {
  needing: Needing[]; drafts: Draft[]; runs: RunRow[]; kinds: WienerKinds | undefined; now?: number;
}) {
  const byDigest = new Map(drafts.filter((d) => d.run_identity).map((d) => [d.run_identity!, d]));
  const finished = runs
    .filter((r) => phaseOf(kinds, r.phase)?.tone === "done" && r.ended_at && r.run_identity && byDigest.has(r.run_identity)
                   && now - new Date(r.ended_at).getTime() < WEEK_MS)
    .sort((a, b) => b.ended_at!.localeCompare(a.ended_at!))
    .slice(0, 3);
  return (
    <aside aria-label="Overview" className="flex flex-col gap-3 min-w-0">
      <NeedsYou needing={needing} />
      {finished.length ? (
        <Block title="New results">
          {finished.map((r) => {
            const d = byDigest.get(r.run_identity!)!;
            return (
              <Line key={r.id} title={d.name || "Untitled"} sub={`Finished ${ago(r.ended_at!, now)}`}
                    action={<Action to={analysisAddress(d.id, "run", r.id)} label={`Open results of ${d.name || "Untitled"}`}>Open</Action>} />
            );
          })}
        </Block>
      ) : <Slim title="New results" says="None this week" />}
      <Updates />
      <Activity drafts={drafts} runs={runs} kinds={kinds} byDigest={byDigest} now={now} />
    </aside>
  );
}

function NeedsYou({ needing }: { needing: Needing[] }) {
  if (!needing.length) {
    return (
      <section aria-label="Needs you" className="flex items-center gap-3 px-4 py-[14px] rounded-panel border border-line bg-surface">
        <span aria-hidden className="w-7 h-7 rounded-full border-[1.5px] border-done text-done-ink flex items-center justify-center text-[13px]">✓</span>
        <div className="flex flex-col">
          <h2 className="m-0 text-[14px] font-semibold text-ink">Nothing needs you</h2>
          <span className="text-[12px] text-ink-3">Every choice has been reviewed</span>
        </div>
      </section>
    );
  }
  return (
    <Block title="Needs you" count={needing.length}>
      {needing.map(({ draft, reasons }) => {
        const first = reasons[0];
        const to = first.page === "run" ? analysisAddress(draft.id, "run", first.runId) : analysisAddress(draft.id, first.page);
        return (
          <Line key={draft.id} title={draft.name || "Untitled"} dot={reasons.some((r) => r.bad) ? "bg-needs-you" : "bg-measured"}
                sub={reasons.map((r) => r.text).join(" · ")} bad={reasons.some((r) => r.bad)}
                action={<Action to={to} label={`Review ${draft.name || "Untitled"}`}>{first.bad ? "See why" : "Review"}</Action>} />
        );
      })}
    </Block>
  );
}

/** The registry version's own sentence from the settings menu: the entry drawn as a release. */
function Updates() {
  const menu = useMenu();
  if (menu.error) return <Slim title="Updates" says="Settings did not answer" />;
  const note = (menu.data?.sections ?? []).flatMap((s) => s.entries).find((e) => e.setting.control === "release")?.shown.note;
  if (!note) return <Slim title="Updates" says="Up to date" />;
  return (
    <Block title="Updates" link={<Link to="/settings" className="text-[12px] text-ink-2 no-underline hover:text-ink">Settings ›</Link>}>
      <p className="m-0 text-[12.5px] text-ink-2">{note}</p>
    </Block>
  );
}

type Happened = { at: string; words: string };

/** What happened lately, derived from what the two servers already say: runs started and
 *  finished, analyses changed. Five lines, newest first. */
function Activity({ drafts, runs, kinds, byDigest, now }: {
  drafts: Draft[]; runs: RunRow[]; kinds: WienerKinds | undefined; byDigest: Map<string, Draft>; now: number;
}) {
  const named = (r: RunRow) => (r.run_identity && byDigest.get(r.run_identity)?.name) || null;
  const seen: Happened[] = [
    ...runs.flatMap((r) => {
      const name = named(r);
      if (!name) return [];
      const phase = phaseOf(kinds, r.phase);
      const out: Happened[] = [{ at: r.submitted_at, words: `${name} started` }];
      if (r.ended_at && phase) out.push({ at: r.ended_at, words: `${name} ${phase.tone === "done" ? "finished" : phase.words.toLowerCase()}` });
      return out;
    }),
    ...drafts.map((d) => ({ at: d.updated_at, words: `${d.name || "Untitled"} changed` })),
  ].sort((a, b) => b.at.localeCompare(a.at)).slice(0, 5);
  if (!seen.length) return <Slim title="Activity" says="Nothing yet" />;
  return (
    <Block title="Activity">
      <ul className="list-none m-0 p-0 flex flex-col gap-[7px]">
        {seen.map((h, i) => (
          <li key={i} className="flex justify-between gap-3 text-[12.5px]">
            <span className="text-ink-2 truncate">{h.words}</span>
            <span className="text-ink-3 whitespace-nowrap">{ago(h.at, now)}</span>
          </li>
        ))}
      </ul>
    </Block>
  );
}


function Block({ title, count, link, children }: { title: string; count?: number; link?: ReactNode; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-[10px] px-4 py-[14px] rounded-panel border border-line bg-surface">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="m-0 text-[14px] font-semibold text-ink">
          {title}{count !== undefined && <span className="ml-[6px] text-[12.5px] font-normal text-ink-3">{count}</span>}
        </h2>
        {link}
      </div>
      {children}
    </section>
  );
}

function Slim({ title, says }: { title: string; says: string }) {
  return (
    <section aria-label={title} className="flex items-center justify-between gap-3 px-4 py-[11px] rounded-panel border border-line">
      <h2 className="m-0 text-[13.5px] font-semibold text-ink">{title}</h2>
      <span className="text-[12px] text-ink-3">{says}</span>
    </section>
  );
}

function Line({ title, sub, dot, bad = false, action }: { title: string; sub: string; dot?: string; bad?: boolean; action: ReactNode }) {
  return (
    <div className="flex items-center gap-[10px]">
      {dot && <span aria-hidden className={`w-[7px] h-[7px] shrink-0 rounded-full ${dot}`} />}
      <div className="min-w-0 grow flex flex-col">
        <span className="text-[13px] text-ink truncate">{title}</span>
        <span className={`text-[12px] truncate ${bad ? "text-needs-you-ink" : "text-ink-3"}`}>{sub}</span>
      </div>
      {action}
    </div>
  );
}

function Action({ to, label, children }: { to: string; label: string; children: ReactNode }) {
  return (
    <Link to={to} aria-label={label}
          className="shrink-0 px-[10px] py-1 rounded-control border border-line-2 text-[12px] text-ink no-underline whitespace-nowrap hover:bg-hover">
      {children}
    </Link>
  );
}

