import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { makeClient } from "../../app/queryClient";
import type { AnsweredStep } from "../../build/useBuilder";
import CASES from "../../testing/optional-inputs.json";
import { OptionalInputs } from "./OptionalInputs";

/** The Step tab's cases as Mendel serves them (`ports_with_rules`), recorded and held to the server
 *  by `packages/mendel-api/tests/test_input_rule_ports.py`. */
type Case = keyof typeof CASES;

function draw(name: Case) {
  const onSwitch = vi.fn();
  const { ports, rules } = CASES[name];
  const step = { id: "quast", process: "QUAST", ports, rules, settings: [] } as unknown as AnsweredStep;
  render(<QueryClientProvider client={makeClient()}><OptionalInputs step={step} onSwitch={onSwitch} /></QueryClientProvider>);
  return onSwitch;
}

describe("optional inputs, by their rules (issues 460 and 511)", () => {
  it("says what each adds and what it needs", () => {
    draw("requires");
    expect(within(screen.getByTestId("optional-fasta")).getByText("Adds misassemblies.")).toBeTruthy();
    expect(within(screen.getByTestId("optional-gff")).getByText(/Needs fasta/)).toBeTruthy();
    expect(within(screen.getByTestId("optional-fasta")).getByText("Needed when gff is used.")).toBeTruthy();
  });

  it("switching one on switches on what it needs", () => {
    const onSwitch = draw("requires");
    fireEvent.click(within(screen.getByTestId("optional-gff")).getByRole("radio", { name: "Always" }));
    expect(onSwitch.mock.calls).toEqual([["gff", "required"], ["fasta", "required"]]);
  });

  it("an input another in use forbids is blocked, and says why", () => {
    draw("forbids");
    const reads = screen.getByTestId("optional-reads");
    expect(within(reads).getByText("Off because bam is on. Switch bam off to use this.")).toBeTruthy();
    expect((within(reads).getByRole("radio", { name: "Always" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("a choice of exactly one is a radio group, and picking one switches the others off", () => {
    const onSwitch = draw("one_of");
    const group = screen.getByTestId("group-one_of");
    expect(within(group).getByText("Pick exactly one")).toBeTruthy();
    expect(within(group).getByRole("alert")).toHaveTextContent("exactly one of a, b");
    fireEvent.click(within(group).getByRole("radio", { name: "Use b" }));
    expect(onSwitch.mock.calls).toEqual([["a", "off"], ["b", "required"]]);
  });
});
