import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";

import { Lens, Wordmark } from "./Logo";

it("names itself comeni, and a product's suffix after a slash", () => {
  render(<><Wordmark /><Wordmark suffix="labs" /></>);
  expect(screen.getByRole("img", { name: "comeni" })).toBeTruthy();
  expect(screen.getByRole("img", { name: "comeni/labs" })).toBeTruthy();
});

it("paints co in the accent and the rest in ink, from the tokens", () => {
  const { container } = render(<Wordmark />);
  const strokes = Array.from(container.querySelectorAll("path, circle")).map((el) => el.getAttribute("stroke") ?? el.getAttribute("fill"));
  expect(strokes.length).toBeGreaterThan(6);
  expect(strokes).toContain("var(--action)");
  expect(strokes).toContain("var(--ink)");
  expect(strokes).toContain("var(--glint)");
});

it("drops the glint below 24 px, where it would only blur", () => {
  const glints = (size: number) => {
    const { container } = render(<Lens size={size} />);
    return container.querySelectorAll('[stroke="var(--glint)"]').length;
  };
  expect(glints(16)).toBe(0);
  expect(glints(32)).toBe(1);
});
