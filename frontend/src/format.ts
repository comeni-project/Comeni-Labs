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
  let value = n;
  let unit = 0;
  while (value >= 1024 && unit < UNITS.length - 1) { value /= 1024; unit += 1; }
  const shown = unit > 0 && value < 10 ? value.toFixed(1) : String(Math.round(value));
  return `${shown} ${UNITS[unit]}`;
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
