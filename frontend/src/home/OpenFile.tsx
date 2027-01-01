import { useMutation } from "@tanstack/react-query";
import { useRef } from "react";
import { useNavigate } from "react-router";

import { post } from "../api/client";
import type { components } from "../api/schema";
import { analysisAddress } from "../app/address";
import { Icon } from "../app/rail/icons";

type Opened = components["schemas"]["OpenedFile"];

/** What Build shows once after a file opened rebuilt: why it is not the file as saved. */
export type OpenedState = { differences?: string[] };

/** **Open a pipeline file** (#521): the browser reads a saved `pipeline.yml` and sends its text,
 *  never a path. It opens on Build; when today's tools build it differently, Build says what moved. */
export function OpenFile({ className, label = "Open a pipeline file" }: { className: string; label?: string }) {
  const input = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const open = useMutation({
    mutationFn: async (file: File) =>
      post<Opened>("/pipeline/drafts/import", { text: await file.text(), name: nameOf(file.name) }),
    onSuccess: ({ draft_id, differences }) =>
      navigate(analysisAddress(draft_id, "build"), { state: { differences } satisfies OpenedState }),
  });
  return (
    <>
      <button type="button" onClick={() => input.current?.click()} className={className}
              disabled={open.isPending}>
        <Icon name="registry" size={15} /> {open.isPending ? "Opening…" : label}
      </button>
      <input ref={input} type="file" accept=".yml,.yaml" hidden aria-label="Pipeline file"
             onChange={(e) => {
               const file = e.target.files?.[0];
               e.target.value = "";
               if (file) open.mutate(file);
             }} />
      {open.error && <p role="alert" className="m-0 basis-full text-center text-[12.5px] text-needs-you-ink">
        {open.error.message}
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
