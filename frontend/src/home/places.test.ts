import { describe, expect, it } from "vitest";

import recorded from "../testing/wiener-kinds.json";
import type { Runner } from "../analysis/run/runners";
import type { WienerKinds } from "../wiener/kinds";
import { placesOf } from "./places";
import type { RunRow } from "./progress";

const kinds = recorded as unknown as WienerKinds;

const runner = (name: string, label: string, remote: boolean, problems: string[] = []): Runner => ({
  name, label, kind: remote ? "aws" : "docker-here", kind_label: "", detail: "", how_it_runs: "", remote,
  destination: "", summary: "", problems,
});
const run = (id: string, runner: string, phase: string): RunRow => ({
  id, phase, executor: "x", runner, name: id, submitted_by: "me", submitted_at: "2026-12-31T10:00:00Z",
  tasks_done: 0, tasks_seen: 0, analysis: "d1",
}) as RunRow;

describe("the places a run can go", () => {
  const runners = [runner("local", "This computer", false), runner("aws", "AWS Batch", true),
                   runner("hpc", "Lab cluster", true), runner("azure", "Azure Batch", true, ["The key was refused"])];

  it("every place is drawn alike: its runs in words and one dot", () => {
    const places = placesOf(runners, [run("a", "local", "running"), run("b", "aws", "running"),
      run("c", "hpc", "queued"), run("d", "hpc", "queued"), run("e", "aws", "succeeded")], kinds);
    expect(places.map((p) => [p.label, p.words, p.dot])).toEqual([
      ["This computer", "1 run", "run"],
      ["AWS Batch", "1 run", "run"],
      ["Lab cluster", "2 runs waiting", "queue"],
      ["Azure Batch", "Can't be used", "down"],
    ]);
  });

  it("this computer is the place that is not remote, whatever its kind is called", () => {
    expect(placesOf(runners, [], kinds).filter((p) => p.here).map((p) => p.label)).toEqual(["This computer"]);
  });

  it("an idle place says so", () => {
    expect(placesOf([runner("local", "This computer", false)], [], kinds)[0])
      .toMatchObject({ words: "Idle", dot: "idle", live: [] });
  });

  it("a run on a place since removed still shows, under the name it was sent to", () => {
    const places = placesOf([runner("local", "This computer", false)], [run("a", "old-cluster", "running")], kinds);
    expect(places.map((p) => [p.label, p.words])).toEqual([["This computer", "Idle"], ["old-cluster", "1 run"]]);
  });

  it("running and waiting together count both", () => {
    const places = placesOf([runner("hpc", "Lab cluster", true)],
                            [run("a", "hpc", "running"), run("b", "hpc", "queued")], kinds);
    expect(places[0].words).toBe("1 run · 1 waiting");
  });
});
