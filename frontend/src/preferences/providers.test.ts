import { expect, it } from "vitest";

import { modelName } from "./providers";

it("names a model as a person reads it, without the dialect prefix the server needs", () => {
  expect(modelName("ollama_chat/qwen3:8b")).toBe("qwen3:8b");
  expect(modelName("openai/gpt-5")).toBe("gpt-5");
  expect(modelName("gpt-5")).toBe("gpt-5");
});
