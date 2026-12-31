import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { usePins } from "./pins";

afterEach(() => localStorage.clear());

it("a pin is kept by this browser and survives a reload", () => {
  const first = renderHook(() => usePins());
  act(() => first.result.current.toggle("d1"));
  expect(first.result.current.pinned.has("d1")).toBe(true);
  const again = renderHook(() => usePins());
  expect(again.result.current.pinned.has("d1")).toBe(true);
  act(() => again.result.current.toggle("d1"));
  expect(again.result.current.pinned.has("d1")).toBe(false);
});
