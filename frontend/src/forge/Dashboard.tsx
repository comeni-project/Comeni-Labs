import { useState } from "react";
import { Link } from "react-router";

import { useTitle } from "../app/useTitle";
import { Failed, Loading } from "../ui/States";
import { useProposals, type Summary } from "./api";
import { useForgeOn } from "./useForgeOn";

const panel = "bg-surface border border-line rounded-panel";

type Tab = { id: string; label: string; holds: (s: Summary) => boolean; empty: string };

/** What each tab holds. *Ignored* and *Held* (by the update policy) join with automatic
 *  updates (forge plan, slice 4). */
const TABS: Tab[] = [
  { id: "needs", label: "Needs you", holds: (s) => s.state === "reviewing",
    empty: "Nothing waits for you. Open a tool from the catalogue, or wait for an update." },
  { id: "working", label: "Working", holds: (s) => s.state === "drafting",
    empty: "Nothing is being drafted." },
  { id: "review", label: "In review", holds: (s) => s.state === "in_review",
    empty: "No pull request is open." },
  { id: "merged", label: "Merged, next release", holds: (s) => s.state === "merged",
    empty: "Nothing merged since the last release." },
  { id: "closed", label: "Closed", holds: (s) => s.state === "closed", empty: "Nothing closed." },
];

const REASON: Record<string, string> = { import: "import", recreate: "drafted again", update: "update" };

/** `/forge` · **Forge**: every proposal to the registry by where it stands, the ones that need
 *  you first. A proposal is one tool: an import, a re-draft, or an update upstream made. */
export function Dashboard() {
  useTitle("Forge");
  const list = useProposals();
  const on = useForgeOn();
  const [tab, setTab] = useState("needs");
  if (on.data && !on.data.on) return <ForgeOff />;
  if (list.isPending) return <Loading what="the forge" />;
  if (list.isError || !list.data) return <Failed error={list.error} />;
  const all = list.data.proposals;
  const shown = TABS.find((t) => t.id === tab) ?? TABS[0];
  const rows = all.filter(shown.holds);
  return (
    <div className="overflow-y-auto h-full">
      <div className="page flex flex-col gap-[14px]">
        <div className="flex items-center gap-3">
          <h1 className="m-0 text-[22px] font-semibold flex-1">Forge</h1>
          <Link to="/registry" className="inline-flex items-center h-[34px] px-4 rounded-control border border-line-2 bg-surface text-[13px] font-medium no-underline text-ink">
            Browse the catalogue
          </Link>
        </div>
        <nav aria-label="Proposals by state" className="flex gap-1 border-b border-line">
          {TABS.map((t) => {
            const count = all.filter(t.holds).length;
            return (
              <button key={t.id} type="button" aria-pressed={t.id === shown.id} onClick={() => setTab(t.id)}
                      className={`px-3 py-2 text-[13px] border-0 bg-transparent cursor-pointer border-b-2 ${t.id === shown.id ? "border-action font-semibold text-ink" : "border-transparent text-ink-2"}`}>
                {t.label}{count > 0 && <span className="ml-[6px] text-ink-3">{count}</span>}
              </button>
            );
          })}
        </nav>
        <section aria-label={shown.label} className={panel}>
          {rows.length === 0
            ? <p className="m-0 px-5 py-4 text-ink-2 text-[13.5px]">{shown.empty}</p>
            : (
              <ul className="m-0 p-0 list-none">
                {rows.map((s) => <Row key={s.id} summary={s} />)}
              </ul>
            )}
        </section>
      </div>
    </div>
  );
}

function Row({ summary }: { summary: Summary }) {
  const ids = summary.pieces.map((ref) => ref.replace(/^tool:/, ""));
  const modules = ids.length === 1 ? ids[0] : `${ids.length} pieces`;
  const tests = summary.tests === true ? "tests passed" : summary.tests === false ? "tests failed" : null;
  return (
    <li className="border-t border-line-soft first:border-t-0">
      <Link to={`/forge/${summary.id}`} className="flex items-center gap-4 px-5 py-3 no-underline text-ink hover:bg-surface-2">
        <span className="font-semibold text-[14px] min-w-[120px]">{summary.subject}</span>
        <span className="text-[13px] text-ink-2 flex-1 min-w-0 truncate">
          {REASON[summary.reason] ?? summary.reason} · <span className="font-data">{modules}</span>
        </span>
        {summary.failure && <span className="text-[12.5px] text-needs-you-ink truncate max-w-[280px]">{summary.failure}</span>}
        {tests && <span className={`text-[12.5px] ${summary.tests ? "text-done-ink" : "text-needs-you-ink"}`}>{tests}</span>}
        {summary.waiting > 0 && (
          <span className="pill bg-needs-you-soft text-needs-you-ink">
            {summary.waiting} {summary.waiting === 1 ? "choice waits" : "choices wait"}
          </span>
        )}
      </Link>
    </li>
  );
}

/** The forge is off unless it was switched on when Comeni started. */
function ForgeOff() {
  return (
    <div className="page">
      <section aria-label="The forge is off" className={`${panel} px-5 py-4 flex flex-col gap-2 max-w-[640px]`}>
        <h1 className="m-0 text-[18px] font-semibold">The forge is off</h1>
        <p className="m-0 text-[13.5px] text-ink-2">
          It drafts tools from nf-core and keeps the ones you have up to date, which spends model
          calls and runs tests on this machine, so it only runs when you switch it on: start Comeni
          with <code>make dev FORGE=on</code>, or set <code>COMENI_FORGE=on</code> in <code>.env</code>.
          Its proposals are kept while it is off.
        </p>
      </section>
    </div>
  );
}
