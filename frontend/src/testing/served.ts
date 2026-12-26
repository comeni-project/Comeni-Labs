/** **Test fixtures only.** Hand-built steps given what the server sends with them: each value's
 *  standing (`mendel_api.services.build.standing_of`, pinned by `test_standing.py`) and the card's
 *  groups. The app never works a standing out; only fixtures that skip the server do. */
import type { Standing } from "../build/useBuilder";

type Raw = { name: string; tier: number; optional?: boolean; evidence?: string | null; open?: boolean };

const HEADINGS: [Standing, string][] = [["open", "Needs you"], ["optional", "Optional to answer"],
  ["measured", "Measured"], ["read", "Read from your data by the AI"], ["settled", "Settled by a rule"]];

export function standingOfRaw(s: Raw): Standing {
  if (s.open) return "open";
  if (s.tier === 4 && s.optional) return "optional";
  if (s.tier === 3 && s.evidence === "measured") return "measured";
  if (s.tier === 3 && s.evidence === "read_by_ai") return "read";
  return "settled";
}

export function withStanding<T extends Raw>(s: T): T & { standing: Standing } {
  return { ...s, standing: (s as { standing?: Standing }).standing ?? standingOfRaw(s) };
}

export function served<T extends { settings: Raw[] }>(step: T) {
  const settings = step.settings.map(withStanding);
  return { ...step, settings,
           groups: HEADINGS.map(([standing, heading]) => ({
             standing, heading, names: settings.filter((s) => s.standing === standing).map((s) => s.name) })) };
}
