import { describe, expect, it } from "vitest";

import recorded from "../testing/wiener-kinds.json";
import type { Runner } from "../analysis/run/runners";
import type { WienerKinds } from "../wiener/kinds";
import { inQueue, placesOf } from "./places";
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

  it("a place's waiting runs are in the order they will start", () => {
    const later = { ...run("late", "hpc", "queued"), submitted_at: "2026-12-31T11:00:00Z" };
    const sooner = { ...run("soon", "hpc", "queued"), submitted_at: "2026-12-31T09:00:00Z" };
    expect(placesOf([runner("hpc", "Lab cluster", true)], [later, sooner], kinds)[0].waiting.map((r) => r.id))
      .toEqual(["soon", "late"]);
  });

  it("running and waiting together count both", () => {
    const places = placesOf([runner("hpc", "Lab cluster", true)],
                            [run("a", "hpc", "running"), run("b", "hpc", "queued")], kinds);
    expect(places[0].words).toBe("1 run · 1 waiting");
  });
});

describe("a place in the queue", () => {
  it("is said in plain order", () => {
    expect([1, 2, 3, 4, 11, 12, 13, 21, 22].map(inQueue)).toEqual([
      "Next in the queue", "2nd in the queue", "3rd in the queue", "4th in the queue", "11th in the queue",
      "12th in the queue", "13th in the queue", "21st in the queue", "22nd in the queue",
    ]);
  });
});
