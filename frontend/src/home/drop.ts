import { useRef, useState, type DragEvent } from "react";

/** A dropped folder or file as Mendel looks it up (`locateDropped`): its name and some of its files
 *  by path and size. A browser never says where it is, and nothing of its contents is sent. */
export type Dropped = { kind: "folder" | "file"; name: string; files: { path: string; size: number }[] };

/** What a drop held: each thing for the lookup, and the top-level files themselves, which only the
 *  pipeline way reads (it sends a pipeline.yml's text, as choosing the file does). */
export type Drop = { items: Dropped[]; files: File[] };

/** How many of a folder's files are sent to check it is the right one. */
const SAMPLED = 50;

type Entry = {
  isFile: boolean; isDirectory: boolean; name: string;
  file?: (ok: (f: File) => void, fail?: (e: unknown) => void) => void;
  createReader?: () => { readEntries: (ok: (e: Entry[]) => void, fail?: (e: unknown) => void) => void };
};
type Item = { kind: string; webkitGetAsEntry?: () => Entry | null; getAsEntry?: () => Entry | null; getAsFile: () => File | null };

/** Read a drop: every browser in use gives folders through `webkitGetAsEntry` (web.dev, *drag and
 *  drop directories*). A folder's files are read breadth-first up to `SAMPLED`, for their sizes. */
export async function readDrop(transfer: { items?: ArrayLike<Item>; files?: ArrayLike<File> }): Promise<Drop> {
  const entries = Array.from(transfer.items ?? [])
    .filter((i) => i.kind === "file")
    .map((i) => (i.getAsEntry ?? i.webkitGetAsEntry)?.call(i) ?? null);
  const files = Array.from(transfer.files ?? []);
  if (!entries.length || entries.some((e) => e === null)) {
    return { items: files.map((f) => ({ kind: "file", name: f.name, files: [{ path: f.name, size: f.size }] })), files };
  }
  const items: Dropped[] = [];
  for (const entry of entries as Entry[]) {
    if (entry.isDirectory) items.push({ kind: "folder", name: entry.name, files: await sample(entry) });
    else {
      const file = await asFile(entry);
      items.push({ kind: "file", name: entry.name, files: [{ path: entry.name, size: file.size }] });
    }
  }
  return { items, files };
}

async function sample(folder: Entry): Promise<Dropped["files"]> {
  const found: Dropped["files"] = [];
  const queue: [Entry, string][] = [[folder, ""]];
  while (queue.length && found.length < SAMPLED) {
    const [dir, prefix] = queue.shift()!;
    for (const child of await listed(dir)) {
      if (child.name.startsWith(".")) continue;
      const path = prefix ? `${prefix}/${child.name}` : child.name;
      if (child.isDirectory) queue.push([child, path]);
      else if (found.length < SAMPLED) found.push({ path, size: (await asFile(child)).size });
    }
  }
  return found;
}

/** Every entry of a folder: `readEntries` answers in batches until it answers none. */
async function listed(dir: Entry): Promise<Entry[]> {
  const reader = dir.createReader!();
  const all: Entry[] = [];
  for (;;) {
    const batch = await new Promise<Entry[]>((ok, fail) => reader.readEntries(ok, fail));
    if (!batch.length) return all;
    all.push(...batch);
  }
}

function asFile(entry: Entry): Promise<File> {
  return new Promise((ok, fail) => entry.file!(ok, fail));
}

/** Whether a file is a pipeline file by its name: a saved pipeline is `pipeline.yml`. */
export const isPipeline = (name: string) => /\.ya?ml$/i.test(name);

/** Why a drop or a chosen file is not one pipeline file, in a sentence; `null` when it is. */
export function pipelineProblem(drop: Drop): string | null {
  if (drop.items.some((i) => i.kind === "folder")) return "Drop a folder on Start from your data.";
  if (drop.files.length > 1) return "Drop one pipeline file at a time.";
  const [file] = drop.files;
  if (!file) return "Drop one pipeline file.";
  return isPipeline(file.name) ? null : `${file.name} is not a pipeline file. It should end in .yml.`;
}

/** A drop zone's state: `over` while files are dragged over it. A drag tells nothing of its files'
 *  types until the drop (MDN, *File drag and drop*), so every check runs on drop. Nested elements
 *  fire enter and leave in pairs: the count keeps `over` steady across them. */
export function useDropZone(onDrop: (drop: Drop) => void) {
  const [over, setOver] = useState(false);
  const depth = useRef(0);
  const carriesFiles = (e: DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes("Files");
  return {
    over,
    zone: {
      onDragEnter: (e: DragEvent) => { if (!carriesFiles(e)) return; e.preventDefault(); depth.current += 1; setOver(true); },
      onDragOver: (e: DragEvent) => { if (!carriesFiles(e)) return; e.preventDefault(); if (e.dataTransfer) e.dataTransfer.dropEffect = "copy"; },
      onDragLeave: () => { depth.current = Math.max(0, depth.current - 1); if (!depth.current) setOver(false); },
      onDrop: (e: DragEvent) => {
        e.preventDefault();
        depth.current = 0;
        setOver(false);
        void readDrop(e.dataTransfer as unknown as Parameters<typeof readDrop>[0]).then(onDrop);
      },
    },
  };
}
