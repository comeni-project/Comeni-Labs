/** How a size and a time are said, everywhere in the app: one place, so the same file is never
 *  "50.0 MB" on one screen and "50 MB" on another. */

/** Shown where a value is not known. */
export const ABSENT = "—";

/** Bytes in a gigabyte, for sizes the server gives in gigabytes. */
export const GiB = 2 ** 30;

const UNITS = ["B", "KB", "MB", "GB", "TB"];

/** A size: *980 B*, *1.5 KB*, *50 MB*, *3.2 GB*. One decimal under ten, none above. */
export function bytes(n: number | null | undefined): string {
  if (n === null || n === undefined) return ABSENT;
  return sizeParts(n).join(" ");
}

/** A size as its number and its unit, as `bytes` says it: for a figure drawn in a small circle
 *  with its unit beside it. */
export function sizeParts(n: number): [string, string] {
  const unit = unitOf(n);
  const value = n / 1024 ** unit;
  return [unit > 0 && value < 10 ? value.toFixed(1) : String(Math.round(value)), UNITS[unit]];
}

/** How much of a total is used, both in the total's unit as whole numbers: *13 of 32 GB*. */
export function usedOf(used: number, total: number): string {
  const unit = unitOf(total);
  return `${Math.round(used / 1024 ** unit)} of ${Math.round(total / 1024 ** unit)} ${UNITS[unit]}`;
}

function unitOf(n: number): number {
  let unit = 0;
  for (let value = n; value >= 1024 && unit < UNITS.length - 1; value /= 1024) unit += 1;
  return unit;
}

/** How long ago an ISO time was: *just now*, *12 minutes ago*, *3 hours ago*, *2 days ago*. */
export function ago(iso: string, now: number = Date.now()): string {
  const minutes = Math.max(0, Math.floor((now - Date.parse(iso)) / 60_000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} ${minutes === 1 ? "minute" : "minutes"} ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} ${hours === 1 ? "hour" : "hours"} ago`;
  return `${Math.round(hours / 24)} days ago`;
}
