import { render } from "@testing-library/react";
import { expect, it } from "vitest";

import { Panel } from "./Panel";

it("a panel can be a guide's target", () => {
  render(<Panel title="Folders" guide="data.folders">x</Panel>);
  expect(document.querySelector('section[data-guide="data.folders"]')).not.toBeNull();
});
