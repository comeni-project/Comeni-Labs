import { useLayoutEffect, useState, type RefObject } from "react";

/** Which way a popup opens from its button, and how tall it may be there. */
export type Fit = { opens: "up" | "down"; room: number };

/** Space kept between a popup and the window's edge. */
const GAP = 12;

/** **Where a popup fits** beside its button, read as it opens: below when the space there holds
 *  `wanted`, else on whichever side has more, never past the window's edge. Placement against the
 *  window has to be measured; a page's own layout does not, and stays in CSS. */
export function useFit(anchor: RefObject<HTMLElement | null>, open: boolean, wanted: number): Fit {
  const [fit, setFit] = useState<Fit>({ opens: "down", room: wanted });
  useLayoutEffect(() => {
    if (!open || !anchor.current) return;
    const at = anchor.current.getBoundingClientRect();
    const below = window.innerHeight - at.bottom - GAP, above = at.top - GAP;
    setFit(below >= wanted || below >= above ? { opens: "down", room: below } : { opens: "up", room: above });
  }, [anchor, open, wanted]);
  return fit;
}

/** A popup's height where it opens: the room there, at most 85% of the window, at least 200px. */
export function fitHeight(fit: Fit): string {
  return `${Math.round(Math.max(Math.min(fit.room, window.innerHeight * 0.85), 200))}px`;
}
