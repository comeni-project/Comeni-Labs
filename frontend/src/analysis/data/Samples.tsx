import { useMemo, useRef, useState } from "react";

import { DataTable, type Column } from "../../ui/DataTable";
import { Panel } from "../../ui/Panel";
import { Segmented } from "../../ui/Segmented";
import { SourceTag } from "../../ui/SourceTag";
import { useTypeNames } from "../../build/living/useTypeNames";
import { useBuildCanvas } from "../run/useRuns";
import { FileLocation } from "./FileLocation";
import type { AnalysisData, SheetReport } from "./types";
import { plain } from "./values";

type Sample = AnalysisData["samples"][number];

const words = (id: string) => id.replace(/[_.]/g, " ").replace(/^./, (c) => c.toUpperCase());
type SamplesProps = {
  data: AnalysisData;
  /** Resolves once the rule is saved; rejects when it is refused, and the editor stays open. */
  setRule: (pattern: string | null) => Promise<unknown>;
  confirmRule: () => void;
  undoFix: (index: number) => void;
  setCell: (column: string, sample: string, value: string) => void;
  addColumn: (name: string) => void;
  /** Joins a sample sheet's columns (#515); resolves with what it joined. */
  joinSheet?: (text: string) => Promise<SheetReport>;
  busy?: boolean;
};

/** Each dataset stays visible in its own table; viewing one never hides another. */
export function Samples(props: SamplesProps) {
  const { data, setRule, confirmRule } = props;
  const [showRule, setShowRule] = useState(false);
  const ruleOpen = showRule || (data.rule.origin === "ai" && !data.rule.confirmed) || data.rule_result.unfit > 0;
  const kinds = [...new Set(data.samples.map((sample) => sample.type_id ?? null))]
    .sort((a, b) => (a ?? "").localeCompare(b ?? ""));
  const [report, setReport] = useState<SheetReport | null>(null);
  const [over, setOver] = useState(false);
  const { joinSheet } = props;
  // A refusal is the page's error (`useAnalysisData`); nothing more to say here.
  const join = joinSheet && data.samples.length
    ? (file: File) => void file.text().then(joinSheet).then(setReport, () => setReport(null))
    : undefined;
  return <div data-testid="samples-drop" className={`flex flex-col gap-4 rounded-panel ${over ? "outline-2 outline-dashed outline-now" : ""}`}
              onDragOver={join && ((e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); setOver(true); } })}
              onDragLeave={join && (() => setOver(false))}
              onDrop={join && ((e) => {
                e.preventDefault(); setOver(false);
                const file = e.dataTransfer.files[0];
                if (file) join(file);
              })}>
    {ruleOpen && <ReadingRule data={data} setRule={setRule} confirmRule={confirmRule} />}
    {report && <Joined report={report} total={data.samples.length} onDismiss={() => setReport(null)} />}
    {kinds.map((kind, index) => <SampleTable key={kind ?? "other"} {...props} kind={kind}
      onSheet={index === 0 ? join : undefined}
      ruleOpen={ruleOpen} onShowRule={() => setShowRule(true)} />)}
  </div>;
}

const few = (names: string[]) => names.length > 8 ? `${names.slice(0, 8).join(", ")} and ${names.length - 8} more` : names.join(", ");
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** What a sample sheet joined, and everything it could not place, until dismissed. */
function Joined({ report, total, onDismiss }: { report: SheetReport; total: number; onDismiss: () => void }) {
  const joined = report.joined ?? [];
  const lines = [
    report.missing?.length ? `${count(report.missing.length, "sample has", "samples have")} no row: ${few(report.missing)}.` : "",
    report.unmatched?.length ? `${count(report.unmatched.length, "row matches", "rows match")} no sample: ${few(report.unmatched)}.` : "",
    report.ambiguous?.length ? `${count(report.ambiguous.length, "row matches", "rows match")} two samples that differ only in case, so ${report.ambiguous.length === 1 ? "it was" : "they were"} not joined: ${few(report.ambiguous)}.` : "",
    ...(report.skipped ?? []).map((s) => `Column ${s.column} was skipped: ${s.reason}.`),
  ].filter(Boolean);
  return (
    <section role="status" aria-label="Sample sheet joined"
             className="p-3 rounded-panel border border-line bg-surface text-[13px] text-ink-2 flex gap-3">
      <div className="min-w-0 flex-1">
        <p className="m-0 text-ink font-medium">
          {joined.length
            ? <>Joined {joined.join(", ")} for {report.matched} of {total} samples, matched by <span className="font-data">{report.sample_column}</span>.</>
            : <>Matched {report.matched} of {total} samples by <span className="font-data">{report.sample_column}</span>, but no column was joined.</>}
        </p>
        {lines.length > 0 && <ul className="m-0 mt-2 pl-5">{lines.map((line) => <li key={line}>{line}</li>)}</ul>}
      </div>
      <button type="button" onClick={onDismiss}
              className="self-start border-0 bg-transparent px-2 py-1 text-ink-2 cursor-pointer hover:text-ink rounded-control">
        Dismiss
      </button>
    </section>
  );
}

/** *Add a sample sheet*: the browser reads the file and sends its text, never a path. */
function SheetButton({ onSheet, busy }: { onSheet: (file: File) => void; busy: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  return <>
    <button type="button" disabled={busy} onClick={() => input.current?.click()}
            className="h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[12.5px] text-now-ink cursor-pointer">
      Add a sample sheet
    </button>
    <input ref={input} type="file" accept=".csv,.tsv,.txt" hidden aria-label="Sample sheet"
           onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) onSheet(file); }} />
  </>;
}

function SampleTable({ data, undoFix, setCell, addColumn, busy = false, kind, ruleOpen, onShowRule, onSheet }: SamplesProps & {
  kind: string | null; ruleOpen: boolean; onShowRule: () => void; onSheet?: (file: File) => void;
}) {
  const pipeline = useBuildCanvas(data.draft_id);
  const channels = pipeline.data?.canvas?.channels ?? [];
  const usedTypes = new Set(channels.filter((c) => c.grain === "sample").map((c) => c.type_id));
  const typeName = useTypeNames();
  const [filter, setFilter] = useState<"all" | "check">("all");
  const [find, setFind] = useState("");
  const [adding, setAdding] = useState(false);
  const flagged = useMemo(() => new Set(data.checks.map((c) => c.sample)), [data.checks]);
  // Flagged for one measurement, so only that column's bar is amber (an assembly odd in its
  // contigs is not odd in its length).
  const odd = useMemo(() => new Set(data.checks.map((c) => `${c.sample}|${c.measurement ?? ""}`)), [data.checks]);
  const ofKind = data.samples.filter((s) => (s.type_id ?? null) === kind);
  const title = kind ? typeName(kind) : "Other samples";
  const flaggedCount = ofKind.filter((sample) => flagged.has(sample.id)).length;
  const rows = ofKind.filter((s) => (filter === "all" || flagged.has(s.id))
    && s.name.toLowerCase().includes(find.trim().toLowerCase()));

  const paired = ofKind.filter((s) => s.files.length === 2).length > ofKind.length / 2;
  const facts = [...new Set(ofKind.flatMap((s) => s.facts.map((f) => f.measurement)))].sort();
  const units = Object.fromEntries(data.summary.compare_by.map((c) => [c.measurement, c.unit]));
  const top = Object.fromEntries(facts.map((m) => [m, Math.max(0, ...ofKind.map((s) => {
    const v = s.facts.find((f) => f.measurement === m)?.value;
    return typeof v === "number" ? v : 0;
  }))]));
  const columns: Column<Sample>[] = [
    { id: "name", header: "Sample", width: "minmax(140px,1.2fr)", cell: (s) => (
      <span className="flex items-center gap-2 min-w-0">
        <span className={`truncate font-medium ${s.left_out ? "text-ink-3 line-through" : "text-ink"}`}>{s.name}</span>
        {s.key !== s.name && (
          <span className="font-data text-[11.5px] text-ink-3 truncate" title="What its results are called: a tool cannot be given every name.">{s.key}</span>
        )}
        {s.left_out && <BringBack sample={s} data={data} undoFix={undoFix} busy={busy} />}
      </span>
    ) },
    { id: "usage", header: "Pipeline use", width: "180px", cell: (s) => {
      const used = !s.left_out && usedTypes.has(s.type_id ?? "");
      return <span title={s.left_out ? "You excluded this sample from runs." : used ? "This sample matches a sample input of the current pipeline." : "This pipeline does not take this type of sample."}
        className={`inline-block px-2 py-1 rounded-control text-[12px] ${used ? "bg-done-soft text-done-ink" : "bg-surface-2 text-ink-3"}`}>
        {s.left_out ? "Left out" : used ? "Used by this pipeline" : channels.length ? "Other data" : "No pipeline yet"}
      </span>;
    } },
    ...(paired
      ? [{ id: "r1", header: "Read 1", cell: (s: Sample) => s.files[0] ? <FileLocation path={s.files[0]} /> : <Mono>—</Mono> },
         { id: "r2", header: "Read 2", cell: (s: Sample) => s.files[1] ? <FileLocation path={s.files[1]} /> : <Mono>—</Mono> }]
      : [{ id: "file", header: "File", cell: (s: Sample) => <span className="flex gap-2 min-w-0">{s.files.map((path) => <FileLocation key={path} path={path} />)}</span> }]),
    ...facts.map((m) => ({ id: `fact-${m}`, header: words(m), width: top[m] > 0 ? "170px" : "110px", cell: (s: Sample) => {
      const value = s.facts.find((f) => f.measurement === m)?.value;
      if (typeof value !== "number" || top[m] <= 0) return <Mono>{plain(value, units[m])}</Mono>;
      const amber = odd.has(`${s.id}|${m}`);
      return (
        <span className="flex items-center gap-2 min-w-0">
          <span aria-hidden="true" className="shrink-0 w-[72px] h-[6px] rounded-full bg-surface-2 flex overflow-hidden">
            <span data-testid="fact-bar" className={`rounded-full ${amber ? "bg-measured" : "bg-now-mid"}`}
                  style={{ width: `${Math.max(4, (100 * value) / top[m])}%` }} />
          </span>
          <Mono>{plain(value, units[m])}</Mono>
        </span>
      );
    } })),
    ...Object.entries(data.columns).map(([name, values]) => ({ id: `col-${name}`, header: name, width: "130px",
      cell: (s: Sample) => (
        <input aria-label={`${name} for ${s.name}`} defaultValue={values[s.id] ?? ""}
               onBlur={(e) => { if ((values[s.id] ?? "") !== e.target.value.trim())
                 setCell(name, s.id, e.target.value.trim()); }}
               className="w-full h-7 px-2 border border-line rounded-control bg-surface text-[12.5px] text-ink" />
      ) })),
  ];

  return (
      <Panel title={title} hint={
        <span className="flex items-center gap-2 flex-wrap">
          <span>{ofKind.length} samples · {ofKind.reduce((n, s) => n + s.files.length, 0)} files · {ofKind.filter((s) => !s.left_out).length} included{paired ? " · 2 files per paired sample" : " · 1 file per sample"}</span>
          {!ruleOpen && (
            <button type="button" onClick={onShowRule}
                    className="border-0 bg-transparent p-0 text-[12.5px] font-semibold text-now-ink cursor-pointer">How</button>
          )}
        </span>
      } actions={
        <span className="flex items-center gap-2 flex-wrap">
          <Segmented<"all" | "check"> label={`Show ${title}`} value={filter} onChange={setFilter}
                                     options={[{ id: "all", label: "All" }, { id: "check", label: `To check · ${flaggedCount}` }]} />
          <input aria-label={`Find a sample in ${title}`} placeholder="Find a sample" value={find} onChange={(e) => setFind(e.target.value)}
                 className="h-[32px] w-[180px] px-[10px] border border-line-2 rounded-control bg-surface text-[13px] text-ink" />
          {adding ? <AddColumn onAdd={(name) => {
            // A column that exists is not added again: its values stay.
            if (!(name in data.columns)) addColumn(name);
            setAdding(false);
          }} />
            : <button type="button" onClick={() => setAdding(true)}
                      className="h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[12.5px] text-now-ink cursor-pointer">
                + Add column
              </button>}
          {onSheet && <SheetButton onSheet={onSheet} busy={busy} />}
        </span>
      }>
        <DataTable label={`${title} samples`} rows={rows} columns={columns} rowKey={(s) => s.id}
                   height={Math.min(560, 38 * Math.max(rows.length, 3))} highlight={(s) => flagged.has(s.id)} />
        <p className="m-0 px-5 py-3 border-t border-line-soft text-[12.5px] text-ink-3">
          Pipeline use shows which samples enter the current pipeline; left-out samples are excluded.
          {" "}
          Columns follow the kind of data: paired reads get read 1 and read 2, assemblies one file. Add a column for a
          condition or a batch, or for a fact nothing measured, such as strandedness, or drop a sample sheet here to
          join its columns by sample name.
        </p>
      </Panel>
  );
}

function Mono({ children }: { children: React.ReactNode }) {
  return <span className="font-data text-[12px] text-ink-2 truncate">{children}</span>;
}

function BringBack({ sample, data, undoFix, busy }: { sample: Sample; data: AnalysisData; undoFix: (i: number) => void; busy: boolean }) {
  const index = data.fixes.findIndex((f) => f.kind === "leave_out" && f.sample === sample.id);
  if (index < 0) return null;
  return (
    <>
    {data.fixes[index].by === "ai" && <SourceTag source="ai" />}
    <button type="button" disabled={busy} onClick={() => undoFix(index)} aria-label={`Bring ${sample.name} back`}
            className="shrink-0 h-6 px-2 rounded-control border border-line-2 bg-surface text-[11.5px] text-ink-2 cursor-pointer">
      left out · undo
    </button>
    </>
  );
}

function AddColumn({ onAdd }: { onAdd: (name: string) => void }) {
  const [name, setName] = useState("");
  return (
    <span className="flex items-center gap-1">
      <input aria-label="New column" placeholder="condition" value={name} onChange={(e) => setName(e.target.value)}
             className="h-[32px] w-[130px] px-2 border border-line-2 rounded-control bg-surface text-[13px] text-ink" />
      <button type="button" disabled={!name.trim()} onClick={() => onAdd(name.trim())}
              className="h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[12.5px] text-ink cursor-pointer">Add</button>
    </span>
  );
}

function ReadingRule({ data, setRule, confirmRule }: {
  data: AnalysisData; setRule: (pattern: string | null) => Promise<unknown>; confirmRule: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [pattern, setPattern] = useState(data.rule.pattern ?? "{sample}_R{read}.fastq.gz");
  const { samples, unfit } = data.rule_result;
  const paired = data.samples.filter((s) => s.files.length === 2).length > data.samples.length / 2;
  // The rule counts every sample it made; the page counts those kept (walk 2026-11-17).
  const leftOut = data.samples.filter((s) => s.left_out).length;
  return (
    <section aria-label="How the samples were read"
             className="flex flex-col gap-[10px] px-5 py-4 bg-surface border border-line rounded-panel">
      <div className="flex items-center gap-2">
        {/* AI until the person keeps it: confirmed, it is theirs. */}
        <SourceTag source={data.rule.origin === "ai" && !data.rule.confirmed ? "ai"
          : data.rule.origin === "rule" ? "rule" : "you"} />
        <span className="text-[15px] font-semibold text-ink">How the samples were read</span>
        {data.rule.confirmed && <span className="text-[12.5px] text-done-ink">· confirmed</span>}
      </div>
      {data.rule.reason && <span className="text-[12.5px] text-ink-3">{data.rule.reason}</span>}
      <div className="grid grid-cols-[minmax(0,auto)_auto_minmax(0,1fr)] gap-x-3 gap-y-1 items-center text-[13px]">
        {data.scan.examples.map(([file, sample, read]) => (
          <span key={file} data-testid="rule-example" className="contents">
            <span className="font-data text-[12px] text-ink-2 break-all">{file}</span>
            <span className="text-ink-3">→</span>
            <span>sample <b>{sample}</b>{read ? `, read ${read}` : ""}</span>
          </span>
        ))}
      </div>
      <span className="text-[13px] text-ink-2">
        {data.rule.pattern ? <>Rule <span className="font-data">{data.rule.pattern}</span>: </>
          : paired ? "Paired by name: " : "One sample per file: "}
        <b>{samples} {samples === 1 ? "sample" : "samples"}</b>{paired ? ", paired" : ""}
        {leftOut > 0 ? `; ${leftOut} left out` : ""}.
        {unfit > 0 && ` ${unfit} ${unfit === 1 ? "file did" : "files did"} not fit the pattern.`}
      </span>
      {editing ? (
        <span className="flex items-center gap-2 flex-wrap">
          <input aria-label="Reading rule" value={pattern} onChange={(e) => setPattern(e.target.value)}
                 className="h-[32px] w-[320px] max-w-full px-[10px] border border-line-2 rounded-control bg-surface font-data text-[12.5px] text-ink" />
          <button type="button" onClick={() => setRule(pattern.trim()).then(() => setEditing(false), () => undefined)}
                  className="h-[32px] px-3 rounded-control bg-action text-on-action shadow-raise border-0 text-[12.5px] font-semibold cursor-pointer">
            Use this rule
          </button>
          {data.rule.pattern && (
            <button type="button" onClick={() => setRule(null).then(() => setEditing(false), () => undefined)}
                    className="h-[32px] px-3 rounded-control border border-line-2 bg-surface text-[12.5px] text-ink cursor-pointer">
              Pair by name again
            </button>
          )}
          <span className="text-[12px] text-ink-3">{"{sample}"} is the sample's name, {"{read}"} is 1 or 2.</span>
        </span>
      ) : (
        <span className="flex gap-2">
          {!data.rule.confirmed && (
            <button type="button" onClick={confirmRule}
                    className="h-[30px] px-[11px] rounded-control border border-line-2 bg-surface text-[12.5px] text-ink cursor-pointer">
              Looks right
            </button>
          )}
          <button type="button" onClick={() => setEditing(true)}
                  className="h-[30px] px-[11px] rounded-control border border-line-2 bg-surface text-[12.5px] text-ink cursor-pointer">
            Change the rule
          </button>
        </span>
      )}
    </section>
  );
}
