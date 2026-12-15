import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { AuthoringTurn } from "../api/types";
import { Queue, waiting } from "./Queue";

const AT = "2026-12-08T10:00:00Z";
const t = (seq: number, role: "person" | "assistant", state: AuthoringTurn["state"], text = ""): AuthoringTurn =>
  ({ seq, role, state, text, base_revision: 0, at: AT });

describe("messages waiting their turn", () => {
  it("are the person's messages behind the answer being written", () => {
    const turns = [t(0, "person", "answered", "counts"), t(1, "assistant", "pending"),
      t(2, "person", "answered", "and trim first"), t(3, "assistant", "pending"),
      t(4, "person", "answered", "and sort"), t(5, "assistant", "pending")];
    expect(waiting(turns).map((m) => m.text)).toEqual(["and trim first", "and sort"]);
  });

  it("are none when only one answer is being written", () => {
    expect(waiting([t(0, "person", "answered", "x"), t(1, "assistant", "pending")])).toEqual([]);
    expect(waiting([t(0, "person", "answered", "x"), t(1, "assistant", "answered")])).toEqual([]);
  });

  it("can each be withdrawn, and the answer being written can be stopped to send them now", () => {
    const onWithdraw = vi.fn();
    const onSendNow = vi.fn();
    render(<Queue messages={[t(2, "person", "answered", "and trim first")]} onWithdraw={onWithdraw} onSendNow={onSendNow} />);
    const queue = screen.getByRole("list", { name: "waiting to send" });
    fireEvent.click(within(queue).getByRole("button", { name: "Withdraw “and trim first”" }));
    expect(onWithdraw).toHaveBeenCalledWith(2, "and trim first");
    fireEvent.click(screen.getByRole("button", { name: "Send now" }));
    expect(onSendNow).toHaveBeenCalled();
  });
});
