import type { AuthoringSession, Step } from "../../api/types";
import TOOLS from "../../testing/tool-families.json";

/** A static session carrying **every state the agent's thread can be in** — the page to look at
 * without a server, and what the browser check compares.
 *
 * The RNA-seq spine four steps in: a person's request, an answered turn with its working trail,
 * a question asked, a refusal, and a turn still working. Shaped by the generated types, so a
 * server change this page cannot draw fails `tsc` here as well as in the live path.
 */

/** Each tool's family as the agents' toolsets say it, recorded (`testing/tool-families.json`, held
 *  to them by a test), so this page sums a turn up as the live one does. */
const toolFacts = (name: string) =>
  (TOOLS as Record<string, { family: { name: string; one: string; many: string }; writes: boolean }>)[name]
  ?? { family: { name: "other", one: "used a tool", many: "used {n} tools" }, writes: false };

const at = (minute: number) => `2026-09-13T10:${String(minute).padStart(2, "0")}:00+00:00`;

const INDEX = "nf-core/star/genomegenerate@2.7.11b";
const TRIM = "nf-core/trimgalore@2.3.0";
const ALIGN = "nf-core/star/align@2.7.11b";
const SORT = "nf-core/samtools/sort@1.24";

const tool = (seq: number, n: number, name: string, label: string, summary = "", ok = true, running = false) =>
  ({ id: `tool-${seq}-${n}`, kind: "tool", name, label, ok, summary, running });
const thought = (seq: number, n: number, text: string) =>
  ({ id: `say-${seq}-${n}`, kind: "message", text, narration: true });

/** One turn of the demo's script: a turn as the session lists it, and what the agent did in it,
 *  written as the old screen's lines because that reads best here. */
type ScriptLine = { id: string; kind: string; text?: string; name?: string; label?: string; ok?: boolean;
  summary?: string; running?: boolean; node?: string; question_id?: string; question?: string;
  shape?: string; options?: string[]; unit?: string; type_id?: string | null; notice?: string;
  code?: string };
type ScriptTurn = AuthoringSession["turns"][number] & { blocks: ScriptLine[] };

/** The script's lines as the record's events, so the demo draws in the chat. */
function eventsOf(turns: ScriptTurn[]): AuthoringSession["events"] {
  const out: NonNullable<AuthoringSession["events"]> = [];
  let seq = 0;
  for (const t of turns) {
    if (t.role === "person") {
      out.push({ seq: seq++, at: t.at, kind: "said", turn: t.seq, text: t.text, mentions: [], extra: {} });
      continue;
    }
    for (const b of t.blocks) {
      if (b.kind === "message") out.push({ seq: seq++, at: t.at, kind: "text", turn: t.seq, text: b.text ?? "" });
      if (b.kind === "tool") {
        const note = { label: b.label, doing: b.label, ...(b.node ? { node: b.node } : {}) };
        out.push({ seq: seq++, at: t.at, kind: "tool_call", turn: t.seq, call_id: b.id, name: b.name ?? "",
                   arguments: {}, note, ...toolFacts(b.name ?? "") });
        if (!b.running) {
          out.push({ seq: seq++, at: t.at, kind: "tool_result", turn: t.seq, call_id: b.id, name: b.name ?? "",
                     ok: b.ok ?? true, view: null, refusal: b.ok === false ? (b.summary || null) : null, note });
        }
      }
      if (b.kind === "ask") {
        out.push({ seq: seq++, at: t.at, kind: "card", turn: t.seq, card: "question", body: {
          kind: "asked", id: b.question_id, question: b.question, shape: b.shape, options: b.options,
          unit: b.unit, type_id: b.type_id } });
      }
      if (b.kind === "notice") {
        out.push({ seq: seq++, at: t.at, kind: "turn_end", turn: t.seq,
                   reason: b.notice === "limit" ? "limit" : "failed", code: b.code ?? null, text: b.text ?? "" });
      }
    }
  }
  return out;
}

const SCRIPT = [
  { seq: 0, role: "person", state: "answered", base_revision: 0, at: at(0), blocks: [],
    text: "I have 12 paired RNA-seq samples, a genome and its annotation. I want gene counts." },
  { seq: 1, role: "assistant", state: "answered", base_revision: 0, at: at(1), text: "",
    blocks: [
      thought(1, 0, "You want gene counts from paired reads and a genome. Let me record that first."),
      tool(1, 0, "read_goal", "Read the goal", "nothing wanted yet"),
      tool(1, 1, "want", "Wanted counts.matrix"),
      tool(1, 2, "have", "Have fastq.reads, genome.fasta, annotation.gtf"),
      thought(1, 1, "Your reads are paired and 150 bp, so I'll check which aligners suit spliced reads."),
      tool(1, 3, "tools_for", "Looked at the aligners for fastq.reads", "STAR, HISAT2"),
      tool(1, 4, "choose_tool", "Chose STAR for alignment"),
      tool(1, 5, "resolve", "Built the pipeline", "4 steps"),
      { id: "say-1-6", kind: "message", text: "I've set up a gene-counts pipeline: trim, build a STAR "
        + "index, align, then sort.\n\nI picked STAR over HISAT2 because your reads are 150 bp and "
        + "paired, where STAR's splice-aware alignment is the usual choice. It needs more memory — "
        + "about 32 GB for a human genome. If that's a problem, say so and I'll switch to HISAT2." },
      { id: "ask-1", kind: "ask", question_id: "q-strand", question: "Are the reads stranded?",
        shape: "options", options: ["reverse-stranded", "forward-stranded", "unstranded", "I don't know"],
        unit: "", type_id: null },
    ] },
  { seq: 2, role: "person", state: "answered", base_revision: 3, at: at(8), blocks: [],
    text: "Are the reads stranded? reverse-stranded" },
  { seq: 3, role: "assistant", state: "failed", base_revision: 3, at: at(9), text: "",
    blocks: [{ id: "failed-3", kind: "notice", notice: "refusal", code: "MA0002",
      text: "The AI did not answer in time." }] },
  { seq: 4, role: "person", state: "answered", base_revision: 4, at: at(13), blocks: [],
    text: "and what does the sorter do?" },
  { seq: 5, role: "assistant", state: "pending", base_revision: 4, at: at(13), text: "",
    blocks: [thought(5, 0, "I'll look at the sorter's step to explain what it does to your alignments."),
      tool(5, 0, "read_step", "Reading the step samtools_sort", "", true, true)] },
] as unknown as ScriptTurn[];

export const FAKE_SESSION = {
  id: "fake",
  draft_id: "fake-draft",
  name: "rnaseq-counts",
  goal: null,
  facts: [],
  samples: [],
  inputs: [],
  fact_subjects: [],
  decision_revision: 3,
  projection_current: true,
  retired: false,
  usage: { input: 18200, output: 2100, cached: 0, calls: 6, in_flight: true },
  revision: 4,
  row_version: 9,
  model_configured: true,
  steps_total: 4,
  graph: {
    nodes: [
      { id: "star_genomegenerate", contract_id: INDEX, params: [] },
      { id: "trimgalore", contract_id: TRIM, params: [] },
      { id: "star_align", contract_id: ALIGN, params: [] },
      { id: "samtools_sort", contract_id: SORT, params: [] },
    ],
    edges: [
      { from_node: "trimgalore", from_port: "reads", to_node: "star_align", to_port: "reads" },
      { from_node: "star_genomegenerate", from_port: "index", to_node: "star_align", to_port: "index" },
      { from_node: "star_align", from_port: "bam", to_node: "samtools_sort", to_port: "bam" },
    ],
  },
  placement: {
    star_genomegenerate: { x: 40, y: 40 },
    trimgalore: { x: 40, y: 210 },
    star_align: { x: 264, y: 125 },
    samtools_sort: { x: 488, y: 125 },
  },
  turns: SCRIPT.map(({ blocks: _lines, ...turn }) => turn),
  events: eventsOf(SCRIPT),
  working: true,
  ai_unreviewed: [{ node: "star_align", what: "chose nf-core/star/align@2.7.11b",
                   because: "150 bp paired reads: STAR's splice-aware alignment is the usual choice" }],
} as unknown as AuthoringSession;

const port = (name: string, type_id: string, side: "in" | "out", states: string[] = [], gathers = false) =>
  ({ name, type_id, side, met: true, states, gathers });

/** A step's card groups as the server sends them (`StepView.groups`), for the fixture. */
export const groupsOf = (names: Partial<Record<"open" | "optional" | "measured" | "read" | "settled", string[]>>) =>
  ([["open", "Needs you"], ["optional", "Optional to answer"], ["measured", "Measured"],
    ["read", "Read from your data by the AI"], ["settled", "Settled by a rule"]] as const)
    .map(([standing, heading]) => ({ standing, heading, names: names[standing] ?? [] }));

/** Ports for the fixture's steps, in the drawn view's shape. */
export const FAKE_STEPS = {
  star_genomegenerate: { id: "star_genomegenerate", process: "STAR_GENOMEGENERATE", contract_id: INDEX,
    tier: 2, runs: "once", reason: "", settings: [],
    ports: [port("fasta", "genome.fasta", "in"), port("gtf", "annotation.gtf", "in"),
      port("index", "genome.index.star", "out")] },
  trimgalore: { id: "trimgalore", process: "TRIMGALORE", contract_id: TRIM, tier: 2, runs: "per_item", reason: "",
    settings: [], ports: [port("reads", "fastq.reads", "in"),
      port("reads", "fastq.reads", "out", ["trimmed"])] },
  star_align: { id: "star_align", process: "STAR_ALIGN", contract_id: ALIGN, tier: 3, runs: "per_item", reason: "",
    settings: [
      { name: "sjdbOverhang", value: "150", via: "ext", tier: 3, reason: "Read length is 151 bp, measured from your files, minus one.",
        because: "", axis_reason: "", optional: false, evidence: "measured", premise: ["read_length = 151"],
        standing: "measured" as const },
      { name: "outSAMtype", value: "BAM Unsorted", via: "ext", tier: 1, reason: "The next step sorts, so sorting here would be done twice.",
        because: "", axis_reason: "", optional: false, premise: [], standing: "settled" as const },
      { name: "twopassMode", value: "None", via: "ext", tier: 2, reason: "nf-core's default for this module.",
        because: "", axis_reason: "", optional: false, premise: [], standing: "settled" as const },
    ], groups: groupsOf({ measured: ["sjdbOverhang"], settled: ["outSAMtype", "twopassMode"] }), ports: [port("reads", "fastq.reads", "in", ["trimmed"]),
      port("index", "genome.index.star", "in"), port("bam", "alignment.bam", "out")] },
  samtools_sort: { id: "samtools_sort", process: "SAMTOOLS_SORT", contract_id: SORT, tier: 2, runs: "per_item",
    reason: "", settings: [], ports: [port("bam", "alignment.bam", "in"),
      port("bam", "alignment.bam", "out", ["coordinate_sorted"])] },
} as unknown as Record<string, Step>;

/** The fixture's entry channels, in the drawn view's shape. `reads` was measured at 12 samples. */
export const FAKE_CHANNELS = [
  { name: "reads", param: "input", type_id: "fastq.reads", grain: "sample", count: 12, states: [],
    ports: ["trimgalore.reads"] },
  { name: "fasta", param: "fasta", type_id: "genome.fasta", grain: "study", count: null, states: [],
    ports: ["star_genomegenerate.fasta"] },
  { name: "gtf", param: "gtf", type_id: "annotation.gtf", grain: "study", count: null, states: [],
    ports: ["star_genomegenerate.gtf"] },
] as unknown as import("../../api/schema").components["schemas"]["ChannelView"][];

/** 1→1, N→N and N→1, the three collection shapes, on one small graph — `LivingCollect`'s content. */
export const COLLECT_SESSION = {
  ...FAKE_SESSION,
  name: "rnaseq-counts",
  steps_total: 4,
  graph: {
    nodes: [
      { id: "star_align", contract_id: ALIGN, params: [] },
      { id: "trimgalore", contract_id: TRIM, params: [] },
      { id: "fastqc", contract_id: "nf-core/fastqc@0.12.1", params: [] },
      { id: "multiqc", contract_id: "nf-core/multiqc@1.35", params: [] },
    ],
    edges: [
      { from_node: "fastqc", from_port: "zip", to_node: "multiqc", to_port: "reports" },
    ],
  },
  placement: {
    star_align: { x: 420, y: 40 },
    trimgalore: { x: 420, y: 250 },
    fastqc: { x: 196, y: 470 },
    multiqc: { x: 420, y: 470 },
  },
  turns: [],
  working: false,
  ai_unreviewed: [],
} as unknown as AuthoringSession;

export const COLLECT_STEPS = {
  star_align: { id: "star_align", process: "STAR_ALIGN", contract_id: ALIGN, tier: 2, runs: "per_item",
    reason: "", settings: [], ports: [port("index", "genome.index.star", "in"),
      port("bam", "alignment.bam", "out")] },
  trimgalore: { id: "trimgalore", process: "TRIMGALORE", contract_id: TRIM, tier: 2, runs: "per_item",
    reason: "", settings: [], ports: [port("reads", "fastq.reads", "in"),
      port("reads", "fastq.reads", "out", ["trimmed"])] },
  fastqc: { id: "fastqc", process: "FASTQC", contract_id: "nf-core/fastqc@0.12.1", tier: 1, runs: "per_item",
    reason: "", settings: [], ports: [port("reads", "fastq.reads", "in"), port("zip", "qc.report", "out")] },
  multiqc: { id: "multiqc", process: "MULTIQC", contract_id: "nf-core/multiqc@1.35", tier: 2, runs: "once",
    reason: "", settings: [], ports: [port("reports", "qc.report", "in", [], true),
      port("report", "qc.report", "out", ["aggregated"])] },
} as unknown as Record<string, Step>;

export const COLLECT_CHANNELS = [
  { name: "reference", param: "index", type_id: "genome.index.star", grain: "study", count: null,
    states: [], ports: ["star_align.index"] },
  { name: "reads", param: "input", type_id: "fastq.reads", grain: "sample", count: 12,
    states: ["paired"], ports: ["trimgalore.reads"] },
] as unknown as import("../../api/schema").components["schemas"]["ChannelView"][];

const QUAST = "nf-core/quast@5.2.0";
const assemblyPort = (name: string, type_id: string, side: "in" | "out", optional = false) =>
  ({ name, type_id, side, met: true, states: [], gathers: false, optional });

/** `?fake=ports`: an assembly check with QUAST's many inputs and outputs (#494), next to a short
 *  step in the same column, so a tall step and its neighbour can be looked at together. */
export const PORTS_SESSION = {
  ...FAKE_SESSION,
  name: "assembly-qc",
  working: false,
  turns: [],
  ai_unreviewed: [],
  graph: {
    nodes: [
      { id: "spades", contract_id: "nf-core/spades@4.1.0", params: [] },
      { id: "quast", contract_id: QUAST, params: [] },
      { id: "fastqc", contract_id: "nf-core/fastqc@0.12.1", params: [] },
    ],
    edges: [{ from_node: "spades", from_port: "scaffolds", to_node: "quast", to_port: "consensus" }],
  },
  placement: { spades: { x: 40, y: 40 }, quast: { x: 264, y: 40 }, fastqc: { x: 264, y: 297 } },
} as unknown as AuthoringSession;

export const PORTS_STEPS = {
  spades: { id: "spades", process: "SPADES", contract_id: "nf-core/spades@4.1.0", tier: 2, runs: "per_item",
    reason: "", settings: [], ports: [assemblyPort("illumina", "fastq.reads", "in"),
      assemblyPort("scaffolds", "assembly.fasta", "out"), assemblyPort("contigs", "assembly.fasta", "out"),
      assemblyPort("gfa", "assembly.graph", "out"), assemblyPort("log", "log.text", "out")] },
  quast: { id: "quast", process: "QUAST", contract_id: QUAST, tier: 2, runs: "once", reason: "", settings: [],
    ports: [assemblyPort("consensus", "assembly.fasta", "in"), assemblyPort("fasta", "genome.fasta", "in", true),
      assemblyPort("gff", "annotation.gff", "in", true), assemblyPort("bam", "alignment.bam", "in", true),
      assemblyPort("bai", "alignment.bai", "in", true), assemblyPort("reads", "fastq.reads", "in", true),
      assemblyPort("results", "qc.report", "out"), assemblyPort("tsv", "qc.table", "out"),
      assemblyPort("report", "qc.report", "out")] },
  fastqc: { id: "fastqc", process: "FASTQC", contract_id: "nf-core/fastqc@0.12.1", tier: 1, runs: "per_item",
    reason: "", settings: [], ports: [assemblyPort("reads", "fastq.reads", "in"), assemblyPort("zip", "qc.report", "out")] },
} as unknown as Record<string, Step>;

/** A `pipeline.yml` in the server's layout for the fake pages: two steps with their provenance,
 *  settings and inputs, so the outline, folds and reasons have something real to show. */
export const FAKE_FILE = `version: 9
intent:
  want:
  - counts.matrix
facts:
  measurements:
  - measurement: read_length
    value: 151
    source: measured
steps:
- id: trimgalore
  module:
    contract_id: ${TRIM}
    digest: sha256:9a1f
  why:
    tier: 2
    source: resolver
    reason: STAR asks for trimmed reads
  settings: []
- id: star_align
  module:
    contract_id: ${ALIGN}
    digest: sha256:f02b
  process: STAR_ALIGN
  why:
    tier: 3
    source: resolver
    reason: 'rule implementation:alignment where read_length is 150: STAR''s seed search suits long
      reads; Dobin et al. 2013'
  settings:
  - name: sjdbOverhang
    value: '150'
    via: ext
    why:
      tier: 3
      reason: Read length is 151 bp, measured from your files, minus one.
  - name: outSAMtype
    value: BAM Unsorted
    via: ext
    why:
      tier: 1
      reason: The next step sorts.
  - name: twopassMode
    value: None
    via: ext
    why:
      tier: 2
      reason: nf-core's default for this module.
  inputs:
  - port: reads
    source: trimgalore.reads
  - port: index
    source: star_genomegenerate.index
decisions:
- key: producer:alignment.bam
  chosen: ${ALIGN}
gate: null
`;
