import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { FilesChanged } from "./FilesChanged";

const BODY = {
  since: 41,
  added: 2, removed: 1,
  before: "steps:\n  - id: star_align\n    min_mqs: 10\n",
  after: "steps:\n  - id: hisat2_align\n    min_mqs: 20\n  - id: sort\n",
  changes: [
    { family: "producer", key: '{"states":[],"type_id":"alignment.bam"}', before: { type_id: "alignment.bam", states: [], contract: "nf-core/star/align@2.7.11b" },
      after: { type_id: "alignment.bam", states: [], contract: "nf-core/hisat2/align@2.2.2" }, revision: "r1", because: "little memory" },
    { family: "parameter", key: "min_mqs", before: null, after: { name: "min_mqs", value: 20 }, revision: "r2", because: "stricter" },
  ],
};

describe("what a turn changed", () => {
  it("lists each change, before struck through and after highlighted, with the AI's reason", () => {
    render(<FilesChanged body={BODY} onRevoke={vi.fn()} />);
    const card = screen.getByRole("group", { name: "Changed the pipeline" });
    expect(card).toHaveTextContent("+2");
    expect(card).toHaveTextContent("−1");
    const tool = within(card).getByRole("listitem", { name: "Tool for alignment.bam" });
    expect(within(tool).getByTestId("before")).toHaveTextContent("nf-core/star/align@2.7.11b");
    expect(within(tool).getByTestId("after")).toHaveTextContent("nf-core/hisat2/align@2.2.2");
    expect(within(tool).getByText("AI")).toBeVisible();
    expect(tool).toHaveTextContent("little memory");
    const setting = within(card).getByRole("listitem", { name: "Setting min_mqs" });
    expect(within(setting).getByTestId("before")).toHaveTextContent("the rule's choice");
  });

  it("takes back one change, or the whole turn in reverse order", () => {
    const onRevoke = vi.fn();
    render(<FilesChanged body={BODY} onRevoke={onRevoke} />);
    fireEvent.click(within(screen.getByRole("listitem", { name: "Setting min_mqs" })).getByRole("button", { name: "Revoke" }));
    expect(onRevoke).toHaveBeenLastCalledWith(["r2"], 41);
    fireEvent.click(screen.getByRole("button", { name: "Revoke all" }));
    expect(onRevoke).toHaveBeenLastCalledWith(["r1", "r2"], 41);
  });

  it("shows the file with each change marked, and steps through them", () => {
    render(<FilesChanged body={BODY} onRevoke={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Show the file" }));
    const file = screen.getByRole("region", { name: "pipeline.yml, changed" });
    expect(within(file).getAllByTestId("removed").map((r) => r.textContent)).toContain("  - id: star_align");
    expect(within(file).getAllByTestId("added").map((r) => r.textContent)).toContain("  - id: hisat2_align");
    expect(within(file).getByText("1 of 1")).toBeVisible();
    expect(within(file).getAllByTestId("change-mark").length).toBe(1);
  });
});

describe("a change already taken back", () => {
  it("offers no Revoke, says it changed since, and Revoke all goes", () => {
    render(<FilesChanged body={BODY} onRevoke={vi.fn()} revocable={["r1"]} />);
    const setting = screen.getByRole("listitem", { name: "Setting min_mqs" });
    expect(within(setting).queryByRole("button", { name: "Revoke" })).toBeNull();
    expect(setting).toHaveTextContent("changed since");
    expect(within(screen.getByRole("listitem", { name: "Tool for alignment.bam" }))
      .getByRole("button", { name: "Revoke" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "Revoke all" })).toBeNull();
  });
});

describe("a fact the agent recorded", () => {
  it("reads as the fact and its value", () => {
    render(<FilesChanged onRevoke={vi.fn()} body={{ ...BODY, changes: [
      { family: "fact", key: "read_length", before: null, after: { observation_id: "o1", value: 151 }, revision: "r9", because: null },
    ] }} />);
    const fact = screen.getByRole("listitem", { name: "Fact read_length" });
    expect(within(fact).getByTestId("after")).toHaveTextContent("151");
    expect(within(fact).getByTestId("before")).toHaveTextContent("not set");
  });
});
