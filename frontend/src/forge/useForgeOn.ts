import { useQuery } from "@tanstack/react-query";

import { get } from "../api/client";
import type { components } from "../api/schema";

/** Whether the forge was switched on when Comeni started (`COMENI_FORGE`): the rail shows the
 *  Forge only then (forge plan, slice 4). */
export function useForgeOn() {
  return useQuery({
    queryKey: ["forge", "switch"],
    queryFn: () => get<components["schemas"]["ForgeSwitch"]>("/health/forge"),
    staleTime: Infinity,
  });
}
