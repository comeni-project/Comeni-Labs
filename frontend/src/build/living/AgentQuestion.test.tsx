import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { expect, it, vi } from "vitest";

import { AgentQuestion, type Question } from "./AgentQuestion";

it("a data question sends the person to the analysis's Data page, and takes no file", () => {
  const question: Question = { id: "q1", question: "Which reads are yours?", shape: "data", options: [],
    unit: "", type_id: "reads.fastq" };
  render(
    <MemoryRouter initialEntries={["/a/d1/build"]}>
      <Routes>
        <Route path="/a/:draft/build" element={<AgentQuestion question={question} onAnswer={vi.fn()} />} />
      </Routes>
    </MemoryRouter>,
  );
  expect(screen.getByRole("link", { name: "Open Data" }).getAttribute("href")).toBe("/a/d1/data");
  expect(document.querySelector("input[type=file]")).toBeNull();
});
