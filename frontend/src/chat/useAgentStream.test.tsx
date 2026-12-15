import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { AgentEvent } from "./events";
import { ended, reset, said, text } from "./testEvents";
import { useAgentStream } from "./useAgentStream";

class FakeSource {
  static made: FakeSource[] = [];
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  listeners: Record<string, ((event: { data: string }) => void)[]> = {};
  closed = false;
  url: string;
  constructor(url: string) { this.url = url; FakeSource.made.push(this); }
  addEventListener(kind: string, listener: (event: { data: string }) => void) {
    (this.listeners[kind] ??= []).push(listener);
  }
  emit(kind: string, data: unknown) {
    for (const l of this.listeners[kind] ?? []) l({ data: JSON.stringify(data) });
  }
  close() { this.closed = true; }
}

beforeEach(() => {
  reset();
  FakeSource.made = [];
  vi.stubGlobal("EventSource", FakeSource);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("opens the stream after the last event the page already has", () => {
  const recorded: AgentEvent[] = [said(1, "hi"), text(2, "hello")];
  renderHook(() => useAgentStream("s1", recorded));
  expect(FakeSource.made[0].url).toBe("/api/pipeline/authoring/s1/events/stream?after=1");
});

it("adds live events once, by seq, to what was recorded", () => {
  const recorded: AgentEvent[] = [said(1, "hi")];
  const { result } = renderHook(() => useAgentStream("s1", recorded));
  const live = text(2, "hello");
  act(() => FakeSource.made[0].onmessage?.({ data: JSON.stringify(live) }));
  act(() => FakeSource.made[0].onmessage?.({ data: JSON.stringify(live) }));
  expect(result.current.events.map((e) => e.seq)).toEqual([0, 1]);
});

it("grows a turn's text as pieces arrive, and drops them when the whole text lands", () => {
  const recorded = [said(1, "hi")];
  const { result } = renderHook(() => useAgentStream("s1", recorded));
  act(() => FakeSource.made[0].emit("delta", { turn: 2, delta: "Hel" }));
  act(() => FakeSource.made[0].emit("delta", { turn: 2, delta: "lo" }));
  expect(result.current.streaming).toEqual({ 2: "Hello" });
  act(() => FakeSource.made[0].onmessage?.({ data: JSON.stringify(text(2, "Hello")) }));
  expect(result.current.streaming).toEqual({});
});

it("drops a turn's pieces when the page's own read already has its text", () => {
  const { result, rerender } = renderHook(({ rec }) => useAgentStream("s1", rec),
    { initialProps: { rec: [said(1, "hi")] as AgentEvent[] } });
  act(() => FakeSource.made[0].emit("delta", { turn: 2, delta: "Hel" }));
  rerender({ rec: [said(1, "hi"), text(2, "Hello")] });
  expect(result.current.streaming).toEqual({});
});

it("says it lost the stream, and keeps what it had, when the connection drops", () => {
  const { result } = renderHook(() => useAgentStream("s1", [said(1, "hi")]));
  act(() => FakeSource.made[0].onerror?.());
  expect(result.current.connected).toBe(false);
  expect(result.current.events).toHaveLength(1);
});

it("closes the stream when the page leaves", () => {
  const { unmount } = renderHook(() => useAgentStream("s1", []));
  unmount();
  expect(FakeSource.made[0].closed).toBe(true);
});

it("works without a stream where the browser has none", () => {
  vi.stubGlobal("EventSource", undefined);
  const { result } = renderHook(() => useAgentStream("s1", [said(1, "hi")]));
  expect(result.current.events).toHaveLength(1);
  expect(result.current.connected).toBe(false);
});

it("tells the page when a live event belongs to a turn it does not list", () => {
  const onUnknownTurn = vi.fn();
  renderHook(() => useAgentStream("s1", [said(1, "hi")], { knownTurns: [1], onUnknownTurn }));
  act(() => FakeSource.made[0].onmessage?.({ data: JSON.stringify(said(3, "and trim first")) }));
  expect(onUnknownTurn).toHaveBeenCalledTimes(1);
  act(() => FakeSource.made[0].onmessage?.({ data: JSON.stringify(text(1, "hello")) }));
  expect(onUnknownTurn).toHaveBeenCalledTimes(1);
});

it("forgets live events the record no longer has, after a retry deleted them", () => {
  // Final review, issue 1: Retry deletes the failed turn's events; the page kept the live copy
  // of its failure, and the turn showed "failed" with Retry until a reload.
  const first = [said(0, "hi")];
  const { result, rerender } = renderHook(({ recorded }) => useAgentStream("s1", recorded),
    { initialProps: { recorded: first } });
  const failure = ended(1, "failed", 0, "MA0010");
  act(() => FakeSource.made[0].onmessage?.({ data: JSON.stringify(failure) }));
  expect(result.current.events.map((e) => e.kind)).toEqual(["said", "turn_end"]);
  const retried = [...first, { ...text(1, "Hello"), seq: failure.seq + 1 }];
  rerender({ recorded: retried });
  expect(result.current.events.map((e) => e.kind)).toEqual(["said", "text"]);
});

it("lets the record win over a live event with the same seq", () => {
  const hi = said(0, "hi");
  const { result, rerender } = renderHook(({ recorded }) => useAgentStream("s1", recorded),
    { initialProps: { recorded: [hi] } });
  const stale = text(1, "old words");
  act(() => FakeSource.made[0].onmessage?.({ data: JSON.stringify(stale) }));
  rerender({ recorded: [hi, { ...stale, text: "new words" } as AgentEvent] });
  expect(result.current.events.at(-1)).toMatchObject({ text: "new words" });
});
