import { render } from "@testing-library/react";
import { expect, it } from "vitest";

import kinds from "../testing/mendel-kinds.json";
import { ProviderMark } from "./ProviderMark";

it("draws each provider's own logo, and letters for a server the lab runs", () => {
  const providers = kinds.providers;
  expect(providers.length).toBeGreaterThan(0);
  for (const provider of providers) {
    const { container, unmount } = render(<ProviderMark provider={provider} />);
    if (provider.logo) expect(container.querySelector("svg path"), provider.id).not.toBeNull();
    else expect(container.textContent, provider.id).toBe(provider.mark);
    unmount();
  }
});

it("a logo Mendel names but the browser lacks falls back to the letters", () => {
  const { container } = render(<ProviderMark provider={{ label: "New", mark: "N", logo: "nobody" }} />);
  expect(container.querySelector("svg")).toBeNull();
  expect(container.textContent).toBe("N");
});
