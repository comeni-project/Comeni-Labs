import { useState } from "react";
import { useNavigate } from "react-router";

import { post, put } from "../api/client";
import { analysisAddress } from "../app/address";
import { isPipeline, type Drop, type Dropped } from "./drop";

type Located = { name: string; kind: "folder" | "file"; folders: string[] };

/** What starting from dropped data is doing: looking them up, asking which of two folders, or
 *  refusing, in a sentence. */
export type DataStart =
  | { state: "idle" } | { state: "looking" }
  | { state: "choose"; item: string; folders: string[]; found: string[]; named: string }
  | { state: "refused"; why: string };

/** **Start from dropped data** (drop-to-start spec): the drop's names and sizes are looked up under
 *  the data roots, and the analysis starts with the folders found ticked. Nothing is uploaded. */
export function useStartFromData() {
  const navigate = useNavigate();
  const [now, setNow] = useState<DataStart>({ state: "idle" });

  const start = async (folders: string[], name: string) => {
    setNow({ state: "looking" });
    try {
      const { id } = await post<{ id: string }>("/pipeline/drafts", { name });
      await put(`/data/${encodeURIComponent(id)}/folders`, { folders: [...new Set(folders)].sort() });
      navigate(analysisAddress(id, "data"));
    } catch (error) {
      setNow({ state: "refused", why: (error as Error).message });
    }
  };

  const take = async (drop: Drop) => {
    if (drop.items.length && drop.items.every((i) => i.kind === "file" && isPipeline(i.name))) {
      return setNow({ state: "refused", why: "That looks like a pipeline file. Drop it on Open a pipeline file." });
    }
    setNow({ state: "looking" });
    let found: Located[];
    try {
      found = (await post<{ items: Located[] }>("/data/locate", { items: drop.items })).items;
    } catch (error) {
      return setNow({ state: "refused", why: (error as Error).message });
    }
    const missing = found.filter((f) => !f.folders.length).map((f) => f.name);
    if (missing.length) return setNow({ state: "refused", why: cannotFind(missing) });
    const named = nameOf(drop.items);
    const twice = found.find((f) => f.folders.length > 1);
    if (twice) {
      const once = found.filter((f) => f.folders.length === 1).map((f) => f.folders[0]);
      return setNow({ state: "choose", item: twice.name, folders: twice.folders, found: once, named });
    }
    await start(found.map((f) => f.folders[0]), named);
  };

  /** The folder the person picked, when a name matched two: the rest were found once. */
  const choose = (folder: string) => {
    if (now.state !== "choose") return;
    void start([...now.found, folder], now.named);
  };

  return { now, take, choose, clear: () => setNow({ state: "idle" }) };
}

export function cannotFind(names: string[]): string {
  const said = names.length === 1 ? names[0] : names.length === 2 ? `${names[0]} and ${names[1]}`
    : `${names[0]} and ${names.length - 1} more`;
  return `Comeni cannot find ${said} in its data folders. It reads files only there.`;
}

/** A new analysis is named after the one folder dropped; anything else leaves it to the person. */
function nameOf(items: Dropped[]): string {
  return items.length === 1 && items[0].kind === "folder" ? items[0].name : "";
}
