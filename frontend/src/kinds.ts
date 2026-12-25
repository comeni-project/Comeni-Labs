/** Mendel's kinds and their words, served (`GET /api/kinds`, audit 4, X15). The browser keeps no
 *  table of providers: it reads them here. */
import { useQuery } from "@tanstack/react-query";

import { get } from "./api/client";
import type { components } from "./api/schema";

export type MendelKinds = components["schemas"]["MendelKinds"];
export type ProviderView = components["schemas"]["ProviderView"];

export const MENDEL_KINDS_KEY = ["mendel", "kinds"] as const;

export function readMendelKinds(): Promise<MendelKinds> {
  return get<MendelKinds>("/kinds");
}

/** Read once: a vocabulary changes only with a release. */
export function useKinds() {
  return useQuery({ queryKey: MENDEL_KINDS_KEY, queryFn: readMendelKinds, staleTime: Infinity, retry: false });
}
