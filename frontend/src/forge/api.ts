import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { get, post, remove } from "../api/client";
import type { components } from "../api/schema";

type S = components["schemas"];
export type Proposal = S["ForgeProposalView"];
export type ProposalPiece = S["ForgePieceView"];

/** A piece's ref, as the API names it: `tool:star/align`. */
export const refOf = (piece: { kind: string; id: string }) => `${piece.kind}:${piece.id}`;
export type ProposalItem = S["ForgeItemView"];
export type Summary = S["ProposalSummary"];
export type ModuleDiff = S["ModuleDiff"];
export type ForgeSample = S["SampleView"];

/** The forge's proposals, newest first (the dashboard). */
export function useProposals() {
  return useQuery({
    queryKey: ["proposals"],
    queryFn: () => get<S["ForgeProposalList"]>("/forge/proposals"),
    refetchInterval: 10_000,
  });
}

export function useProposal(id: string) {
  return useQuery({
    queryKey: ["proposal", id],
    queryFn: () => get<Proposal>(`/forge/proposals/${id}`),
    refetchInterval: 5_000,
  });
}

/** What changed upstream, module by module: empty for an import. */
export function useUpstream(id: string) {
  return useQuery({
    queryKey: ["proposal", id, "upstream"],
    queryFn: () => get<ModuleDiff[]>(`/forge/proposals/${id}/upstream`),
    staleTime: 60_000,
  });
}

export type Decision = {
  ref: string; item: string; move: "write" | "approve" | "change" | "reject" | "remove";
  expected?: number; value?: unknown; because?: string;
};

/** A person's verbs on one proposal. Each answers with the proposal as it now is; a refused one
 *  (`MF0506: … changed since you looked`) re-reads it, so the page catches up. */
export function useProposalActions(id: string) {
  const client = useQueryClient();
  const settle = {
    onSuccess: (view: Proposal) => {
      client.setQueryData(["proposal", id], view);
      void client.invalidateQueries({ queryKey: ["proposals"] });
    },
    onError: () => client.invalidateQueries({ queryKey: ["proposal", id] }),
  };
  const verb = (path: string) => () => post<Proposal>(`/forge/proposals/${id}/${path}`, {});
  return {
    decide: useMutation({ mutationFn: (d: Decision) => post<Proposal>(`/forge/proposals/${id}/items`, d), ...settle }),
    acceptUnchanged: useMutation({ mutationFn: verb("accept-unchanged"), ...settle }),
    assemble: useMutation({ mutationFn: verb("assemble"), ...settle }),
    test: useMutation({ mutationFn: verb("test"), ...settle }),
    /** `noOwnData`: the person confirms none of their own data is in the change (asked when the
     *  assistant read a file of theirs, `read_own`). */
    publish: useMutation({
      mutationFn: (noOwnData: boolean) => post<Proposal>(`/forge/proposals/${id}/publish`, { no_own_data: noOwnData }), ...settle,
    }),
    merge: useMutation({ mutationFn: verb("merge"), ...settle }),
    close: useMutation({
      mutationFn: (why: string) => post<Proposal>(`/forge/proposals/${id}/close`, { why }), ...settle,
    }),
  };
}

/** A measuring piece's samples: a public file by name, a person's own by fingerprint only. */
export function useSamples(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ["proposal", id, "samples"],
    queryFn: () => get<ForgeSample[]>(`/forge/proposals/${id}/samples`),
    enabled,
  });
}

/** Adding a sample (a public file by its address, or a path to your own, read where it lies), and
 *  recording the expected reports its public cases lack. */
export function useSampleActions(id: string) {
  const client = useQueryClient();
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["proposal", id, "samples"] });
    void client.invalidateQueries({ queryKey: ["proposal", id] });
  };
  return {
    add: useMutation({
      mutationFn: (body: { url: string } | { path: string; own: true }) =>
        post<ForgeSample>(`/forge/proposals/${id}/samples`, body),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: (digest: string) => remove(`/forge/proposals/${id}/samples/${digest}`),
      onSuccess: refresh,
    }),
    record: useMutation({
      mutationFn: () => post<Proposal>(`/forge/proposals/${id}/record`, {}),
      onSuccess: (view: Proposal) => { client.setQueryData(["proposal", id], view); },
    }),
  };
}

/** Opening a proposal: an nf-core module to import, or a registry tool to draft again. */
export function useOpenProposal() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { kind: "import" | "recreate"; path: string; source?: string }) =>
      post<Proposal>("/forge/proposals", input),
    onSuccess: () => client.invalidateQueries({ queryKey: ["proposals"] }),
  });
}

/** `star/align` from `modules/nf-core/star/align` or `nf-core/star/align`. */
export function modulePath(path: string): string {
  return path.replace(/^modules\/nf-core\//, "").replace(/^nf-core\//, "");
}

