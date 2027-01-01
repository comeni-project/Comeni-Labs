import { useState } from "react";
import { Link, Navigate, useParams } from "react-router";
import { useForgeOn } from "./useForgeOn";

import { useTitle } from "../app/useTitle";
import { Failed, Loading } from "../ui/States";
import { ForgeChat } from "./ForgeChat";
import {
  useProposal, useProposalActions, useSampleActions, useSamples, useUpstream,
  type ModuleDiff, type Proposal, type ProposalItem, type ProposalPiece, refOf,
} from "./api";

const panel = "bg-surface border border-line rounded-panel";
const heading = "m-0 px-5 py-4 border-b border-line text-[15px] font-semibold";
const control = "inline-flex items-center h-[30px] px-3 rounded-control text-[12.5px] font-medium cursor-pointer whitespace-nowrap";
const quiet = `${control} border border-line-2 bg-surface text-ink`;
const loud = `${control} border-0 bg-action text-on-action shadow-raise font-semibold`;

const STATE: Record<string, string> = {
  drafting: "being drafted", reviewing: "waiting for you", in_review: "pull request open",
  merged: "merged", closed: "closed",
};
const WHO: Record<string, string> = { ai: "AI", registry: "registry", person: "you" };

/** Equal as values, whatever order their keys were written in. */
function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(Object.entries(value as Record<string, unknown>)
      .sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => [k, canonical(v)]));
  }
  return value;
}
const same = (a: unknown, b: unknown) => JSON.stringify(canonical(a)) === JSON.stringify(canonical(b));
/** A value as a person reads it: text (a piece's code, its declaration) as itself, anything else
 *  as JSON. */
const shown = (value: unknown) => typeof value === "string" ? value : JSON.stringify(canonical(value), null, 2);

/** `/forge/:id` · **A proposal**: what changed upstream, what that does to the contract (each
 *  AI choice marked with its reason, to accept or change), then its tests and pull request.
 *  The forge's agent is in the chat beside it. */
export function ProposalPage() {
  const { id = "" } = useParams();
  const proposal = useProposal(id);
  const on = useForgeOn();
  useTitle(proposal.data ? `Forge · ${proposal.data.subject}` : "Forge");
  if (on.data && !on.data.on) return <Navigate to="/registry" replace />;
  if (proposal.isPending) return <Loading what="the proposal" />;
  if (proposal.isError || !proposal.data) return <Failed error={proposal.error} />;
  const view = proposal.data;
  return (
    <div className="overflow-y-auto h-full">
      <div className="page">
      <div className="grid gap-[14px] items-start lg:grid-cols-[minmax(0,1fr)_420px]">
      <div className="min-w-0 flex flex-col gap-[14px]">
        <header className="flex flex-col gap-1">
          <Link to="/forge" className="text-[12.5px] text-ink-3 no-underline">← Forge</Link>
          <h1 className="m-0 text-[22px] font-semibold">
            {view.subject} <span className="text-ink-3 font-normal text-[15px]">· {reasonOf(view)} · {STATE[view.state] ?? view.state}</span>
          </h1>
          {view.failure && <p role="alert" className="m-0 text-[13px] text-needs-you-ink break-words">{view.failure}</p>}
        </header>
        {view.reason.kind === "update" && <Upstream id={id} />}
        <Contract view={view} />
        {view.pieces.some((p) => p.kind !== "tool") && <Samples id={id} />}
        <Actions view={view} />
        <History view={view} />
      </div>
      <ForgeChat proposal={view} />
      </div>
      </div>
    </div>
  );
}

function reasonOf(view: Proposal): string {
  if (view.reason.kind === "import") return `import of ${view.pieces.map((p) => p.id).join(", ")}`;
  if (view.reason.kind === "recreate") return "drafted again from the registry";
  return `update of ${view.pieces.length} module${view.pieces.length === 1 ? "" : "s"}`;
}

function Upstream({ id }: { id: string }) {
  const diffs = useUpstream(id);
  return (
    <section aria-label="What changed upstream" className={panel}>
      <h2 className={heading}>What changed upstream</h2>
      {diffs.isPending && <Loading what="the upstream change" />}
      {diffs.isError && <Failed error={diffs.error} padded={false} />}
      {diffs.data?.length === 0 && <p className="m-0 px-5 py-4 text-ink-2 text-[13px]">The forge's copy of nf-core cannot show this change yet: sync the catalogue.</p>}
      {diffs.data?.map((diff) => <ModuleChange key={diff.module} diff={diff} />)}
    </section>
  );
}

function ModuleChange({ diff }: { diff: ModuleDiff }) {
  return (
    <div className="px-5 py-4 border-t border-line-soft first:border-t-0 flex flex-col gap-2">
      <h3 className="m-0 text-[14px] font-data">{diff.module}</h3>
      <ul aria-label="Commits" className="m-0 p-0 list-none text-[12.5px] text-ink-2">
        {diff.commits?.map((c) => <li key={c.sha}><span className="font-data">{c.sha.slice(0, 8)}</span> {c.subject}</li>)}
      </ul>
      {diff.files?.map((f) => (
        <details key={f.path} open={(diff.files?.length ?? 0) <= 2}>
          <summary className="cursor-pointer text-[13px] font-data">{f.path}</summary>
          <pre className="m-0 mt-2 p-3 rounded-control bg-surface-2 text-[12px] whitespace-pre-wrap break-words">
            {f.unified.split("\n").map((line, n) => (
              <div key={n} className={line.startsWith("+") && !line.startsWith("+++") ? "text-done-ink"
                : line.startsWith("-") && !line.startsWith("---") ? "text-needs-you-ink" : "text-ink-2"}>{line || " "}</div>
            ))}
          </pre>
        </details>
      ))}
    </div>
  );
}

/** A measuring piece's real files. A public one becomes a fixture of the piece; one of your own
 *  is read where it lies, never copied, and only its start goes to the model. */
function Samples({ id }: { id: string }) {
  const listed = useSamples(id, true);
  const actions = useSampleActions(id);
  const [path, setPath] = useState("");
  const [url, setUrl] = useState("");
  const failed = [actions.add, actions.remove, actions.record].find((a) => a.isError);
  return (
    <section aria-label="Samples" className={panel}>
      <h2 className={heading}>Samples</h2>
      <ul className="m-0 px-5 py-3 list-none flex flex-col gap-1 text-[13px]">
        {(listed.data ?? []).map((s) => (
          <li key={s.digest} className="flex gap-2">
            {s.origin === "public"
              ? <span className="font-data">{s.name}</span>
              : <span className="font-data">your file {s.digest.slice(0, 12)}</span>}
            <span className="text-ink-3">{s.origin === "public" ? "public, kept as a fixture" : "yours, read where it lies"}</span>
            <button type="button" className={`${quiet} ml-auto`} onClick={() => actions.remove.mutate(s.digest)}>Remove</button>
          </li>
        ))}
        {listed.data?.length === 0 && <li className="text-ink-2">No sample yet: the piece is proven on real files.</li>}
      </ul>
      <div className="px-5 pb-4 flex flex-col gap-2 text-[13px]">
        <div className="flex items-center gap-2 flex-wrap">
          <input aria-label="A public file's address" className="border border-line-2 rounded-control px-2 py-1 font-data text-[12.5px] min-w-[280px]"
                 placeholder="https://raw.githubusercontent.com/nf-core/test-datasets/…" value={url} onChange={(e) => setUrl(e.target.value)} />
          <button type="button" className={quiet} disabled={!url} onClick={() => actions.add.mutate({ url })}>Add a public file</button>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <input aria-label="Your file's path" className="border border-line-2 rounded-control px-2 py-1 font-data text-[12.5px] min-w-[280px]"
                 placeholder="/data/run1/sample.tsv" value={path} onChange={(e) => setPath(e.target.value)} />
          <button type="button" className={quiet} disabled={!path} onClick={() => actions.add.mutate({ path, own: true })}>Use my file</button>
        </div>
        <p className="m-0 text-[12px] text-ink-3">Your own file is read where it lies and never copied. Its start goes to the model (the first 8 KB or 200 lines), under its fingerprint, never its name.</p>
        <div><button type="button" className={quiet} onClick={() => actions.record.mutate()}>Record expected reports</button></div>
        {failed && <Failed error={failed.error} padded={false} />}
      </div>
    </section>
  );
}

function Contract({ view }: { view: Proposal }) {
  const actions = useProposalActions(view.id);
  const unchanged = view.pieces.some((m) => m.items.some((i) => i.status === "proposed" && i.registry != null && same(i.value, i.registry)));
  return (
    <section aria-label="The contract" className={panel}>
      <div className="flex items-center gap-3 px-5 py-4 border-b border-line">
        <h2 className="m-0 text-[15px] font-semibold flex-1">The contract</h2>
        {unchanged && (
          <button type="button" className={quiet} disabled={actions.acceptUnchanged.isPending}
                  onClick={() => actions.acceptUnchanged.mutate()}>Accept all unchanged</button>
        )}
      </div>
      {actions.acceptUnchanged.isError && <Failed error={actions.acceptUnchanged.error} />}
      {view.pieces.map((m) => <PieceItems key={refOf(m)} id={view.id} piece={m} open={view.state !== "merged" && view.state !== "closed"} />)}
    </section>
  );
}

function PieceItems({ id, piece, open }: { id: string; piece: ProposalPiece; open: boolean }) {
  const folded = piece.items.filter((i) => i.status === "approved" && i.registry != null && same(i.value, i.registry));
  const rest = piece.items.filter((i) => !folded.includes(i));
  return (
    <div className="border-t border-line-soft first:border-t-0">
      <h3 className="m-0 px-5 pt-4 pb-2 text-[14px] font-data">
        {piece.id}{piece.kind !== "tool" && <span className="text-ink-3 font-normal"> · {piece.kind}</span>} {piece.waiting > 0 && <span className="pill bg-needs-you-soft text-needs-you-ink ml-2">{piece.waiting} waiting</span>}
      </h3>
      {piece.items.length === 0 && <p className="m-0 px-5 pb-4 text-ink-2 text-[13px]">Nothing drafted yet.</p>}
      <ul className="m-0 p-0 list-none">
        {rest.map((item) => <Item key={item.key} id={id} pieceRef={refOf(piece)} item={item} open={open} />)}
      </ul>
      {folded.length > 0 && (
        <details className="px-5 pb-4">
          <summary className="cursor-pointer text-[12.5px] text-ink-3">{folded.length} unchanged from the registry</summary>
          <ul className="m-0 p-0 list-none">
            {folded.map((item) => <li key={item.key} className="py-1 text-[12.5px] font-data text-ink-2">{item.key}</li>)}
          </ul>
        </details>
      )}
    </div>
  );
}

function Item({ id, pieceRef, item, open }: { id: string; pieceRef: string; item: ProposalItem; open: boolean }) {
  const actions = useProposalActions(id);
  const [editing, setEditing] = useState<string | null>(null);
  const last = item.revisions.at(-1);
  const n = last?.n ?? 0;
  const proposer = [...item.revisions].reverse().find((r) => r.actor !== "person");
  const waits = item.status === "proposed" || item.status === "reopened";
  const decide = (move: "approve" | "reject" | "change" | "remove", value?: unknown) =>
    actions.decide.mutate({ ref: pieceRef, item: item.key, move, expected: n, value },
                          { onSuccess: () => setEditing(null) });
  const changed = item.registry != null && !same(item.value, item.registry);
  const isText = typeof item.value === "string";
  return (
    <li className={`px-5 py-3 border-t border-line-soft flex flex-col gap-2 ${waits ? "bg-needs-you-soft/30" : ""}`}>
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-data text-[13px] font-semibold">{item.key}</span>
        <span className="text-[12px] text-ink-3">{item.status}</span>
        {proposer && <span className={`pill text-[11.5px] ${proposer.actor === "ai" ? "bg-ai-soft text-ai" : "bg-surface-2 text-ink-2"}`}>{WHO[proposer.actor] ?? proposer.actor}</span>}
        {last?.by && last.actor === "person" && <span className="text-[12px] text-ink-3">decided by {last.by}</span>}
      </div>
      {proposer?.because && <p className="m-0 text-[12.5px] text-ink-2">{proposer.because}</p>}
      {changed && (
        <pre aria-label="The registry's value" className="m-0 p-2 rounded-control bg-surface-2 text-[12px] line-through text-ink-3 whitespace-pre-wrap break-words">{shown(item.registry)}</pre>
      )}
      {editing === null
        ? <pre className="m-0 p-2 rounded-control bg-surface-2 text-[12px] whitespace-pre-wrap break-words">{shown(item.value)}</pre>
        : <textarea aria-label={`New value of ${item.key}`} value={editing} onChange={(e) => setEditing(e.target.value)}
                    rows={Math.min(14, editing.split("\n").length + 1)} className="font-data text-[12px] p-2 rounded-control border border-line-2" />}
      {open && (
        <div className="flex gap-2">
          {editing === null ? (
            <>
              {waits && <button type="button" className={loud} onClick={() => decide("approve")}>Accept</button>}
              <button type="button" className={quiet} onClick={() => setEditing(shown(item.value))}>Change</button>
              {waits && <button type="button" className={quiet} onClick={() => decide("reject")}>Reject</button>}
              {!waits && item.status !== "removed" && <button type="button" className={quiet} onClick={() => decide("remove")}>Remove</button>}
            </>
          ) : (
            <>
              <button type="button" className={loud} onClick={() => {
                if (isText) { decide("change", editing); return; }
                try { decide("change", JSON.parse(editing)); } catch { /* the textarea says what is wrong below */ }
              }}>Save</button>
              <button type="button" className={quiet} onClick={() => setEditing(null)}>Cancel</button>
            </>
          )}
        </div>
      )}
      {editing !== null && !isText && !parses(editing) && <p className="m-0 text-[12px] text-needs-you-ink">This is not valid JSON yet.</p>}
      {actions.decide.isError && <Failed error={actions.decide.error} padded={false} />}
    </li>
  );
}

function parses(text: string): boolean {
  try { JSON.parse(text); return true; } catch { return false; }
}

function Actions({ view }: { view: Proposal }) {
  const actions = useProposalActions(view.id);
  const [why, setWhy] = useState("");
  const [noOwnData, setNoOwnData] = useState(false);
  const open = view.state === "drafting" || view.state === "reviewing" || view.state === "in_review";
  const tested = view.tests ? (view.tests.passed ? "passed" : `failed${view.tests.says ? `: ${view.tests.says}` : ""}`) : "not run";
  const failed = [actions.assemble, actions.test, actions.publish, actions.merge, actions.close].find((a) => a.isError);
  return (
    <section aria-label="Tests and pull request" className={panel}>
      <h2 className={heading}>Tests and pull request</h2>
      <dl className="m-0 px-5 py-4 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-[13px]">
        <dt className="text-ink-3">Assembly</dt><dd className="m-0 font-data">{view.assembly ? view.assembly.slice(0, 12) : "not assembled"}</dd>
        <dt className="text-ink-3">Tests</dt><dd className="m-0">{tested}</dd>
        <dt className="text-ink-3">Pull request</dt><dd className="m-0">{view.pull_request ? `#${view.pull_request}` : "none"}</dd>
      </dl>
      {view.ready.length > 0 && view.state === "reviewing" && (
        <div className="px-5 pb-3">
          <p className="m-0 text-[12.5px] text-ink-3">Before it can be published:</p>
          <ul className="m-0 pl-5 text-[12.5px] text-ink-2">{view.ready.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      )}
      {view.read_own && view.state === "reviewing" && (
        <label className="px-5 pb-3 flex gap-2 items-start text-[12.5px] text-ink-2">
          <input type="checkbox" checked={noOwnData} onChange={(e) => setNoOwnData(e.target.checked)} className="mt-[2px]" />
          <span>The assistant read one of my own files while drafting. I checked the items: none of its data (a sequence, a sample's name, a line of the file) is in this change, which will be public.</span>
        </label>
      )}
      {open && (
        <div className="px-5 pb-4 flex gap-2 flex-wrap items-center">
          <button type="button" className={quiet} disabled={actions.assemble.isPending} onClick={() => actions.assemble.mutate()}>Assemble</button>
          <button type="button" className={quiet} disabled={!view.assembly || actions.test.isPending} onClick={() => actions.test.mutate()}>Run tests</button>
          <button type="button" className={loud} disabled={view.ready.length > 0 || view.state !== "reviewing" || (view.read_own && !noOwnData) || actions.publish.isPending} onClick={() => actions.publish.mutate(!!view.read_own && noOwnData)}>Publish</button>
          {view.state === "in_review" && <button type="button" className={loud} disabled={actions.merge.isPending} onClick={() => actions.merge.mutate()}>Merge</button>}
          <span className="flex-1" />
          {view.state !== "in_review" && <>
          <input aria-label="Why close it" value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Why close it?"
                 className="h-[30px] px-2 rounded-control border border-line-2 text-[12.5px]" />
          <button type="button" className={quiet} disabled={!why.trim() || actions.close.isPending} onClick={() => actions.close.mutate(why.trim())}>Close</button></>}
        </div>
      )}
      {failed && <Failed error={failed.error} />}
    </section>
  );
}

const EVENT: Record<string, string> = {
  opened: "Opened", drafted: "Drafted", assembled: "Assembled", assembly_failed: "Assembly failed",
  tested: "Tested", published: "Published", unpublished: "Pull request closed", merged: "Merged",
  rebased: "Moved to a newer upstream change", closed: "Closed",
};

function History({ view }: { view: Proposal }) {
  return (
    <section aria-label="History" className={panel}>
      <h2 className={heading}>History</h2>
      <ol className="m-0 px-5 py-3 pl-9 text-[12.5px] text-ink-2">
        {view.events.map((e, n) => (
          <li key={n}>{EVENT[e.kind] ?? e.kind}{e.by ? ` · ${e.by}` : ""}</li>
        ))}
      </ol>
    </section>
  );
}
