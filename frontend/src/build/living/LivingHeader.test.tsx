import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { FAKE_SESSION } from "./fake";
import { LivingHeader } from "./LivingHeader";

function header(openQuestions: number) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <LivingHeader session={FAKE_SESSION} view="canvas" onView={vi.fn()} onRun={vi.fn()} running={false}
                    openQuestions={openQuestions} />
    </QueryClientProvider>,
  );
}

describe("the builder's header", () => {
  it("names the two views Canvas and Pipeline file", () => {
    header(0);
    expect(screen.getByTestId("living-view-canvas")).toHaveTextContent(/^Canvas$/);
    expect(screen.getByTestId("living-view-artifact")).toHaveTextContent(/^Pipeline file$/);
  });

  it("says how many questions need the person, and nothing when none do", () => {
    header(0);
    expect(screen.queryByTestId("needs-you-chip")).toBeNull();
  });

  it.each([[1, "1 question needs you"], [2, "2 questions need you"]])("with %i open says %s", (n, words) => {
    header(n);
    expect(screen.getByTestId("needs-you-chip")).toHaveTextContent(words);
  });
});

describe("the header as the boards draw it", () => {
  const draw = (session: typeof FAKE_SESSION, runnable = false, openQuestions = 0) => render(
    <QueryClientProvider client={new QueryClient()}>
      <LivingHeader session={session} view="canvas" onView={vi.fn()} onRun={vi.fn()} running={false}
                    runnable={runnable} openQuestions={openQuestions} />
    </QueryClientProvider>,
  );

  it("says the agent is working as a chip, in the now colour", () => {
    draw(FAKE_SESSION);
    const chip = screen.getByTestId("living-status");
    expect(chip).toHaveTextContent(/^working$/);
    expect(chip.getAttribute("data-tone")).toBe("now");
  });

  it("says built in the done colour, and never claims the pipeline is valid", () => {
    draw({ ...FAKE_SESSION, working: false } as typeof FAKE_SESSION);
    const chip = screen.getByTestId("living-status");
    expect(chip).toHaveTextContent(/^built$/);
    expect(chip.getAttribute("data-tone")).toBe("done");
    expect(screen.queryByText(/valid/i)).toBeNull();
  });

  it("says an outdated pipeline in the needs-you colour", () => {
    draw({ ...FAKE_SESSION, working: false, projection_current: false } as typeof FAKE_SESSION);
    expect(screen.getByTestId("living-status").getAttribute("data-tone")).toBe("needs-you");
  });

  it("draws an unavailable Run as the quiet button, not a faded main one", () => {
    draw(FAKE_SESSION, false);
    expect(screen.getByTestId("living-run").className).not.toMatch(/bg-action/);
  });

  it("says no revision number", () => {
    draw(FAKE_SESSION);
    expect(screen.getByTestId("living-header")).not.toHaveTextContent(/revision/);
  });

  const complete = { ...FAKE_SESSION, working: false } as typeof FAKE_SESSION;

  it("keeps Run locked while a question needs the person, even when every step is added (issue 385)", () => {
    draw(complete, true, 1);
    expect(screen.getByTestId("living-run")).toBeDisabled();
  });

  it("offers Run once nothing needs the person", () => {
    draw(complete, true, 0);
    expect(screen.getByTestId("living-run")).toBeEnabled();
  });

  it("keeps Run locked while the agent is working", () => {
    draw(FAKE_SESSION, true, 0);
    expect(screen.getByTestId("living-run")).toBeDisabled();
  });

  it("does not say built in the done colour while a question needs the person (issue 385)", () => {
    draw(complete, true, 1);
    const chip = screen.getByTestId("living-status");
    expect(chip).toHaveTextContent(/^built$/);
    expect(chip.getAttribute("data-tone")).toBe("now");
  });
});

describe("an empty pipeline's chip (issue 399)", () => {
  it("does not call a pipeline with no steps complete", async () => {
    const { StatusChip } = await import("./LivingHeader");
    const empty = { ...FAKE_SESSION, working: false, graph: { nodes: [], edges: [] } } as typeof FAKE_SESSION;
    render(<StatusChip session={empty} />);
    expect(screen.getByTestId("living-status")).not.toHaveTextContent(/complete/i);
    expect(screen.getByTestId("living-status")).toHaveTextContent(/nothing built yet/i);
  });
});
