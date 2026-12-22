import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { served } from "../../testing/served";
import type { AnsweredStep } from "../useBuilder";
import { FAKE_SESSION, FAKE_STEPS } from "./fake";
import { type CardKind, StepCard } from "./StepCard";
import { valuesOf } from "./values";

/** Audit 4, X12: the card worked out its groups again and put an optional value left unset in
 *  "Optional to answer" and in "Settled by a rule"; the totals counted it once. */
describe("a value the person may leave", () => {
  it("is on the card once, where the totals count it", () => {
    const prefix = { name: "prefix", value: null, via: "ext", tier: 4, reason: "", because: "",
      axis_reason: "", optional: true, premise: [] };
    const step = served({ ...FAKE_STEPS.star_align, settings: [...FAKE_STEPS.star_align.settings, prefix] }) as unknown as AnsweredStep;
    render(<QueryClientProvider client={new QueryClient()}>
      <StepCard node="star_align" kind={"settings" as CardKind} onKind={vi.fn()} step={step} graph={FAKE_SESSION.graph}
                onSetParam={vi.fn()} onEdit={vi.fn()} onClose={vi.fn()} onSwitchInput={vi.fn()} onWhole={vi.fn()} />
    </QueryClientProvider>);
    expect(screen.getAllByText("prefix")).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Settled by a rule" })).toHaveTextContent("2");
    expect(valuesOf([step])).toMatchObject({ optional: 1, settled: 2, measured: 1, open: 0 });
  });
});
