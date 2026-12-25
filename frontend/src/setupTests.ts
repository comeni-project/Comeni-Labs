import { vi } from "vitest";
import "@testing-library/jest-dom";

/** Supply dimensions because happy-dom has no layout engine.
 * TanStack's virtualizer reads offsetWidth/offsetHeight and observes them on mount, replacing
 * initialRect. A zero-height viewport renders no rows, so list tests must also assert that
 * relevant rows appear before checking virtualization bounds (A67).
 */
if (typeof HTMLElement !== "undefined") {
  for (const [name, value] of [["offsetWidth", 1200], ["offsetHeight", 600]] as const) {
    Object.defineProperty(HTMLElement.prototype, name, { configurable: true, get: () => value });
  }
}

/** **No test opens a real stream.** happy-dom's `EventSource` connects to localhost; a page that
 *  follows a conversation would try it in every screen test. A test that is about the stream
 *  stubs its own (`vi.stubGlobal("EventSource", …)`), which replaces this one. */
class QuietSource {
  onmessage = null;
  onerror = null;
  url: string;
  constructor(url: string) {
    this.url = url;
  }
  addEventListener(): void {}
  close(): void {}
}
Object.defineProperty(globalThis, "EventSource", { configurable: true, writable: true, value: QuietSource });

/** **Wiener's kinds, as it serves them.** `testing/wiener-kinds.json` is the route's answer, held
 *  to it by `packages/wiener-api/tests/test_kinds_route.py`; every screen test reads phases'
 *  words and tones from it, as the app does from Wiener. `wiener/kinds.test.ts` tests the module
 *  itself. */
vi.mock("./wiener/kinds", async (importActual) => {
  const actual = await importActual<typeof import("./wiener/kinds")>();
  const { default: recorded } = await import("./testing/wiener-kinds.json");
  return { ...actual, useWienerKinds: () => ({ data: recorded as import("./wiener/kinds").WienerKinds }) };
});

/** **Mendel's kinds, as it serves them**: `testing/mendel-kinds.json`, held to the route by
 *  `packages/mendel-api/tests/infrastructure/test_kinds_route.py`. */
vi.mock("./kinds", async (importActual) => {
  const actual = await importActual<typeof import("./kinds")>();
  const { default: recorded } = await import("./testing/mendel-kinds.json");
  return { ...actual, useKinds: () => ({ data: recorded as import("./kinds").MendelKinds }) };
});
