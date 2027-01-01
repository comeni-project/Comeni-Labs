import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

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

/** **A forge door**: its children only when the forge is on. Hidden while the switch is unknown or
 *  cannot be read, so a door never flashes on an install where the forge is off. Every forge
 *  action renders inside this; nothing else reads the switch (usability part 1). */
export function ForgeOnly({ children }: { children: ReactNode }) {
  return useForgeOn().data?.on === true ? children : null;
}
