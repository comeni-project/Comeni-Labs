import { useEffect, useState } from "react";

import { EXAMPLES } from "./examples";

const STEP_MS = 55;
const HOLD_STEPS = 28;

/** The example the start page's placeholder is typing, letter by letter, then erasing (#702).
 *  Paused while `paused` (the person is typing), and still under reduced motion: then the first
 *  example sits there whole. Returns the visible text and which example it is. */
export function useTypedExample(paused: boolean): { text: string; index: number } {
  const still = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const [state, setState] = useState({ index: 0, shown: still ? EXAMPLES[0].question.length : 0, erasing: false });

  useEffect(() => {
    if (still || paused) return;
    const timer = setInterval(() => {
      setState(({ index, shown, erasing }) => {
        const full = EXAMPLES[index].question.length;
        if (!erasing) return shown > full + HOLD_STEPS ? { index, shown: full, erasing: true } : { index, shown: shown + 1, erasing };
        return shown <= 2 ? { index: (index + 1) % EXAMPLES.length, shown: 0, erasing: false } : { index, shown: shown - 2, erasing };
      });
    }, STEP_MS);
    return () => clearInterval(timer);
  }, [still, paused]);

  const full = EXAMPLES[state.index].question;
  return { text: full.slice(0, Math.min(state.shown, full.length)), index: state.index };
}
