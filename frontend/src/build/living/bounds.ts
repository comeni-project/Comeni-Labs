import type { Box } from "../useView";

/** **The box around some of the steps**, or `null` when none of them has a place yet: what
 *  Outputs fits so a file's whole way through the pipeline is on screen, and nothing more. */
export function boundsOf(
  ids: string[],
  at: Record<string, { x: number; y: number } | undefined>,
  width: (id: string) => number,
  height: (id: string) => number,
): Box | null {
  const placed = ids.filter((id) => at[id]);
  if (placed.length === 0) return null;
  const left = Math.min(...placed.map((id) => at[id]!.x));
  const top = Math.min(...placed.map((id) => at[id]!.y));
  const right = Math.max(...placed.map((id) => at[id]!.x + width(id)));
  const bottom = Math.max(...placed.map((id) => at[id]!.y + height(id)));
  return { x: left, y: top, w: right - left, h: bottom - top };
}
