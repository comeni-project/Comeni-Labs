import { useMutation } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { useNavigate } from "react-router";

import { post } from "../api/client";
import type { components } from "../api/schema";
import { analysisAddress } from "../app/address";
import { Icon } from "../app/rail/icons";
import { pipelineProblem, type Drop } from "./drop";

type Opened = components["schemas"]["OpenedFile"];

/** What Build shows once after a file opened rebuilt: why it is not the file as saved. */
export type OpenedState = { differences?: string[] };

/** **Open a pipeline file** (#521): the browser reads a saved `pipeline.yml` and sends its text,
 *  never a path. It opens on Build; when today's tools build it differently, Build says what moved. */
/** Opening a pipeline file, by a button or a drop: one check of what it is, then its text is sent.
 *  `error` says in a sentence why a file was not opened. */
export function useOpenPipeline() {
  const navigate = useNavigate();
  const [refused, setRefused] = useState<string | null>(null);
  const open = useMutation({
    mutationFn: async (file: File) =>
      post<Opened>("/pipeline/drafts/import", { text: await file.text(), name: nameOf(file.name) }),
    onSuccess: ({ draft_id, differences }) =>
      navigate(analysisAddress(draft_id, "build"), { state: { differences } satisfies OpenedState }),
  });
  const take = (drop: Drop) => {
    const problem = pipelineProblem(drop);
    setRefused(problem);
    if (!problem) open.mutate(drop.files[0]);
  };
  return { take, pending: open.isPending, error: refused ?? open.error?.message ?? null, clear: () => setRefused(null) };
}

export function OpenFile({ className, label = "Open a pipeline file", opener, quiet = false }: {
  className: string; label?: string;
  /** The opening to use, when the page also takes a dropped file: it shows the problem itself. */
  opener?: ReturnType<typeof useOpenPipeline>;
  quiet?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const own = useOpenPipeline();
  const open = opener ?? own;
  return (
    <>
      <button type="button" onClick={() => input.current?.click()} className={className}
              disabled={open.pending}>
        <Icon name="registry" size={15} /> {open.pending ? "Opening…" : label}
      </button>
      <input ref={input} type="file" accept=".yml,.yaml" hidden aria-label="Pipeline file"
             onChange={(e) => {
               const file = e.target.files?.[0];
               e.target.value = "";
               if (file) open.take({ items: [{ kind: "file", name: file.name, files: [] }], files: [file] });
             }} />
      {!quiet && open.error && <p role="alert" className="m-0 basis-full text-center text-[12.5px] text-needs-you-ink">
        {open.error}
      </p>}
    </>
  );
}

/** The file's own name, unless it is the generic `pipeline.yml`: then the server names it after
 *  what it makes. */
export function nameOf(file: string): string {
  const stem = file.replace(/\.ya?ml$/i, "");
  return stem.toLowerCase() === "pipeline" ? "" : stem;
}
