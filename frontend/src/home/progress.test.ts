import { describe, expect, it } from "vitest";

import recorded from "../testing/wiener-kinds.json";
import type { RunNode } from "../analysis/run/model";
import type { WienerKinds } from "../wiener/kinds";
import { type Draft, type RunRow, latestFor, ownerOf, standing } from "./progress";

const kinds = recorded as unknown as WienerKinds;

const draft = (over: Partial<Draft> = {}): Draft => ({
  id: "d1", name: "Tumour WGS", who: "me", updated_at: "2026-12-31T10:00:00Z", steps: 3, kept: true,
  changed_since_kept: false, questions: [], questions_not_named: 0, run_identity: "sha", ...over,
}) as Draft;

const run = (phase: string): RunRow => ({
  id: "r1", phase, executor: "local", runner: "local", name: "x", submitted_by: "me",
  submitted_at: "2026-12-31T10:00:00Z", tasks_done: 0, tasks_seen: 0, analysis: "d1", run_identity: "sha",
}) as RunRow;

const node = (process: string, done: number, total: number, running = 0, failed = 0): RunNode =>
  ({ id: process, process, done, total, running, failed, attempts: done + running + failed });

describe("where an analysis stands", () => {
  it("a finished run is done, every step", () => {
    expect(standing(draft({ steps: 5 }), run("succeeded"), undefined, kinds))
      .toEqual({ parts: { done: 5, now: 0, ask: 0, failed: 0, todo: 0 }, words: "Done · 5 steps" });
  });

  it("a live run names a step it is on and how many steps are done, the count the bar draws", () => {
    const nodes = [node("fastp", 4, 4), node("BWA", 4, 4), node("Mutect2", 1, 4, 3), node("report", 0, 0)];
    expect(standing(draft({ steps: 4 }), run("running"), nodes, kinds))
      .toEqual({ parts: { done: 2, now: 1, ask: 0, failed: 0, todo: 1 }, words: "Mutect2 · 2 of 4 steps done" });
  });

  it("a failed run names the step that failed", () => {
    const nodes = [node("STARsolo", 8, 8), node("scanpy", 0, 8, 0, 1), node("report", 0, 0)];
    expect(standing(draft(), run("failed"), nodes, kinds))
      .toEqual({ parts: { done: 1, now: 0, ask: 0, failed: 1, todo: 1 }, words: "Failed at scanpy · 1 of 3 steps done" });
  });

  it("a run waiting to start says so, and claims no progress", () => {
    const nodes = [node("fastp", 0, 0), node("BWA", 0, 0)];
    expect(standing(draft({ steps: 2 }), run("queued"), nodes, kinds))
      .toEqual({ parts: { done: 0, now: 0, ask: 0, failed: 0, todo: 2 }, words: "Queued" });
  });

  it("open choices are what needs the person, before any run", () => {
    const d = draft({ run_identity: null, questions_not_named: 2 });
    expect(standing(d, undefined, undefined, kinds))
      .toEqual({ parts: { done: 0, now: 0, ask: 2, failed: 0, todo: 1 }, words: "2 choices to review" });
  });

  it("files to check are not choices: they are named as what they are", () => {
    const d = draft({ run_identity: null, data: { samples: 3, checks: 2, scan: "done", folders: 1 } });
    expect(standing(d, undefined, undefined, kinds).words).toBe("2 to check in Data");
  });

  it("built and never run is ready to run", () => {
    expect(standing(draft({ run_identity: null }), undefined, undefined, kinds))
      .toEqual({ parts: { done: 0, now: 0, ask: 0, failed: 0, todo: 3 }, words: "Ready to run · 3 steps" });
  });

  it("no steps is not built yet", () => {
    expect(standing(draft({ steps: 0 }), undefined, undefined, kinds).words).toBe("Not built yet");
  });

  it("a live run whose steps have not been seen yet says so in the run's own words", () => {
    const s = standing(draft(), run("queued"), undefined, kinds);
    expect(s.parts).toEqual({ done: 0, now: 0, ask: 0, failed: 0, todo: 3 });
    expect(s.words).toMatch(/^[A-Z]/);
    expect(s.words).not.toMatch(/job|task/i);
  });
});

describe("whose run it is", () => {
  it("is the analysis that sent it, among analyses built from the same pipeline", () => {
    const a = draft({ id: "a", name: "Liver", run_identity: "same" });
    const b = draft({ id: "b", name: "Yeast", run_identity: "same" });
    expect(ownerOf({ ...run("running"), analysis: "b", run_identity: "same" }, [a, b])?.name).toBe("Yeast");
    expect(ownerOf({ ...run("running"), analysis: "", run_identity: "other" }, [a, b])).toBeUndefined();
  });
});

describe("which run is an analysis's latest", () => {
  it("is the analysis that sent it, so two analyses with the same pipeline keep their own runs", () => {
    const a = draft({ id: "a", run_identity: "same" });
    const b = draft({ id: "b", run_identity: "same" });
    const mine = { ...run("succeeded"), id: "ra", analysis: "a", run_identity: "same", submitted_at: "2026-12-31T09:00:00Z" };
    const theirs = { ...run("running"), id: "rb", analysis: "b", run_identity: "same", submitted_at: "2026-12-31T10:00:00Z" };
    const latest = latestFor([mine, theirs], [a, b]);
    expect([latest.get("a")?.id, latest.get("b")?.id]).toEqual(["ra", "rb"]);
  });

  it("a run sent before runs carried their analysis is placed by its pipeline", () => {
    const old = { ...run("succeeded"), analysis: "", run_identity: "sha" };
    expect(latestFor([old], [draft()]).get("d1")?.id).toBe("r1");
  });
});
