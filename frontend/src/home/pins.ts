import { useCallback, useState } from "react";

const KEY = "comeni.pins";

const read = (): Set<string> => {
  try { return new Set(JSON.parse(localStorage.getItem(KEY) ?? "[]") as string[]); } catch { return new Set(); }
};

/** **Pinned analyses**, kept by this browser like the chosen runner (spec: a server field can
 *  replace it if pins should follow a person between computers). */
export function usePins() {
  const [pinned, setPinned] = useState(read);
  const toggle = useCallback((id: string) => {
    const next = read();
    if (next.has(id)) next.delete(id); else next.add(id);
    localStorage.setItem(KEY, JSON.stringify([...next].sort()));
    setPinned(next);
  }, []);
  return { pinned, toggle };
}
