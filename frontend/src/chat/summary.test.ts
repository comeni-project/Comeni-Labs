import { describe, expect, it } from "vitest";

import { call, result } from "./testEvents";
import { summarize } from "./summary";

const step = (name: string, ok = true, args: Record<string, unknown> = {}) =>
  ({ call: call(1, name, `${name}-${Math.random()}`, args), result: result(1, name, `x`, ok) });

describe("the activity line", () => {
  it("counts steps by family, in Comeni's words, in the order they came", () => {
    const line = summarize([
      step("read_goal"), step("read_pipeline"), step("read_step"), step("read_step"),
      step("set_value"), step("set_value"), step("choose_tool"), step("resolve"),
    ], 0);
    expect(line.text).toBe("Looked at the pipeline, read 2 steps, set 2 values, chose a tool, built the pipeline");
    expect(line.failed).toBe(0);
  });

  it("names the data, the registry and other changes", () => {
    const line = summarize([step("read_data"), step("find_tools"), step("want"), step("undo")], 0);
    expect(line.text).toBe("Looked at your data, checked the registry, made 2 changes");
  });

  it("never calls reads changes", () => {
    const line = summarize([step("read_module"), step("read_draft"), step("read_proposal")], 0);
    expect(line.text).toBe("Read 3 things");
  });

  it("counts a failed step and still says what was tried", () => {
    const line = summarize([step("set_value", false), step("read_goal")], 0);
    expect(line.text).toBe("Set a value, looked at the pipeline");
    expect(line.failed).toBe(1);
  });

  it("says how long it thought, and reads Worked when there is nothing else", () => {
    expect(summarize([step("read_goal")], 6200).text).toBe("Looked at the pipeline, thought for 6s");
    expect(summarize([], 400).text).toBe("Worked");
  });
});
