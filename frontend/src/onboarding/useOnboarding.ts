import { useQuery, useQueryClient } from "@tanstack/react-query";

import { get } from "../api/client";
import type { components } from "../api/schema";
import { useWrite } from "../preferences/usePreferences";
import { useForgeOn } from "../forge/useForgeOn";
import { STEPS, type Step } from "./steps";

type Onboarding = components["schemas"]["Onboarding"];

/** **What `/onboarding` answers**, one query for the card and the tours. */
export function useOnboardingAnswer() {
  return useQuery({
    queryKey: ["onboarding"],
    queryFn: () => get<Onboarding>("/onboarding"),
    refetchOnWindowFocus: true,
  });
}

/** **The setup card's state**: the server's facts joined to the card's lines. Asked again when the
 *  window comes back into focus, since a person sets things up in another tab and returns. */
export function useOnboarding() {
  const client = useQueryClient();
  const write = useWrite();
  const answer = useOnboardingAnswer();
  const forge = useForgeOn().data?.on === true;
  const facts = answer.data?.facts ?? {};
  const steps: (Step & { isDone: boolean })[] = STEPS.filter((s) => !s.forMaintainers || forge)
    .map((s) => ({ ...s, isDone: facts[s.fact] === true }));
  const done = steps.filter((s) => s.isDone).length;
  return {
    ready: !!answer.data,
    shown: answer.data?.card_shown ?? false,
    steps,
    count: { done, all: steps.length },
    /** Why Hide did not stick, when it did not. */
    error: write.error,
    hide: () => write.mutate({ key: "system.setup_card", value: false },
                             { onSettled: () => client.invalidateQueries({ queryKey: ["onboarding"] }) }),
  };
}
