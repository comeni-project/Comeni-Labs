export type DiffRow = { kind: "same" | "removed" | "added"; text: string };

/** Two texts as one list of lines: unchanged, removed and added, in reading order (a longest
 *  common subsequence over lines; `pipeline.yml` is a few hundred lines). */
export function lineDiff(before: string, after: string): DiffRow[] {
  const a = before ? before.split("\n") : [];
  const b = after ? after.split("\n") : [];
  const n = a.length;
  const m = b.length;
  const common: Uint32Array[] = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      common[i][j] = a[i] === b[j] ? common[i + 1][j + 1] + 1 : Math.max(common[i + 1][j], common[i][j + 1]);
    }
  }
  const rows: DiffRow[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { rows.push({ kind: "same", text: a[i] }); i++; j++; }
    else if (common[i + 1][j] >= common[i][j + 1]) rows.push({ kind: "removed", text: a[i++] });
    else rows.push({ kind: "added", text: b[j++] });
  }
  while (i < n) rows.push({ kind: "removed", text: a[i++] });
  while (j < m) rows.push({ kind: "added", text: b[j++] });
  return rows;
}

/** Where each change starts: the index of the first row of each run of changed rows. */
export function runsOf(rows: DiffRow[]): number[] {
  return rows.flatMap((row, i) => (row.kind !== "same" && (i === 0 || rows[i - 1].kind === "same") ? [i] : []));
}
