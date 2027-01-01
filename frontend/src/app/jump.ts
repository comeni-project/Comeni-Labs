import type { components } from "../api/schema";
import type { components as wiener } from "../wiener/api/schema";
import { wordsOf, type WienerKinds } from "../wiener/kinds";
import { pipelineAddress } from "./address";

type DraftRow = components["schemas"]["DraftRow"];
type RunRow = wiener["schemas"]["RunRow"];

/** Somewhere the jump search can take you: a saved pipeline or a run. */
/** A catalogue row, as the Registry's search answers it. */
export type ToolRow = { source: string; path: string; tool_version?: string | null; state: string };

export type Target = {
  kind: "pipeline" | "run" | "tool" | "type";
  id: string;
  label: string;
  detail: string;
  to: string;
  phase?: string;
  /** When a run was submitted (ISO 8601). */
  when?: string;
};

const EACH = 8;

/** The pipelines and runs that match what was typed, at most eight of each.
 *
 * Case-insensitive; a pipeline matches on its name, a run on its name or the start of its id.
 * Pipelines come newest first; runs keep the order Wiener gives (newest first). Nothing typed
 * lists the first eight of each. The addresses are the ones Home's links use. */
export function jumpTargets(query: string, drafts: DraftRow[], runs: RunRow[], kinds?: WienerKinds,
                            more: { tools: ToolRow[]; names: Record<string, string> } = { tools: [], names: {} }): {
  pipelines: Target[];
  runs: Target[];
  tools: Target[];
  types: Target[];
} {
  const q = query.trim().toLowerCase();
  const pipelines = [...drafts]
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
    // A pipeline with no name is its short id, as Home shows it (issue 494): a blank row read as
    // nothing at all.
    .filter((d) => !q || d.name.toLowerCase().includes(q) || d.id.toLowerCase().startsWith(q))
    .slice(0, EACH)
    .map((d): Target => ({
      kind: "pipeline", id: d.id, label: d.name || d.id.slice(0, 8),
      // Two analyses with one name are told apart by their short ids (audit finding 6).
      detail: `${d.steps} steps${d.name && drafts.filter((o) => o.name === d.name).length > 1 ? ` · ${d.id.slice(0, 8)}` : ""}`,
      to: pipelineAddress(d),
    }));
  const found = runs
    .filter((r) => !q || r.name.toLowerCase().includes(q) || r.id.toLowerCase().startsWith(q))
    .slice(0, EACH)
    .map((r): Target => ({
      kind: "run", id: r.id, label: r.name || `run ${r.id.slice(0, 8)}`, detail: wordsOf(kinds, r.phase),
      to: `/runs/${r.id}`, phase: r.phase, when: r.submitted_at,
    }));
  // **Tools and data types** (usability part 8): the tools the Registry's own search matched, and
  // the vocabulary's types by name or id. Only once something is typed.
  // Tools named by the words first: the catalogue's ranking also matches the formats a tool reads.
  const named = (t: ToolRow) => (t.path.toLowerCase().startsWith(q) ? 0 : t.path.toLowerCase().includes(q) ? 1 : 2);
  const tools = q ? [...more.tools].sort((a, b) => named(a) - named(b)).slice(0, EACH).map((t): Target => ({
    kind: "tool", id: `${t.source}/${t.path}`, label: t.path,
    detail: `${t.source}${t.tool_version ? ` · ${t.tool_version}` : ""} · ${t.state === "not_imported" ? "not in your registry" : "in your registry"}`,
    to: `/registry?${new URLSearchParams({ q: query.trim(), module: `${t.source}/${t.path}` }).toString()}`,
  })) : [];
  const types = q ? Object.entries(more.names)
    .filter(([id, name]) => id.toLowerCase().includes(q) || name.toLowerCase().includes(q))
    .slice(0, EACH)
    .map(([id, name]): Target => ({ kind: "type", id, label: name, detail: id, to: "/registry/vocabulary" })) : [];
  return { pipelines, runs: found, tools, types };
}
